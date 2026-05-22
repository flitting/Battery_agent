"""FastAPI backend for the battery agent chat frontend."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from contextlib import asynccontextmanager
from datetime import UTC
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import pymysql
from fastapi import FastAPI
from fastapi import File
from fastapi import Form
from fastapi import HTTPException
from fastapi import UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from pydantic import Field
from pymysql.cursors import DictCursor

from agents.battery_agent_system import BatteryAgentSystem
from SOH_model import SOHModel


ROOT_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = ROOT_DIR / "front_end"
IMAGES_DIR = ROOT_DIR / "images"
IMAGES_DIR.mkdir(parents=True, exist_ok=True)
DEFAULT_TITLE = "新建电池对话"

CONVERSATIONS_SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations (
    conversation_id VARCHAR(191) NOT NULL,
    messages_json LONGTEXT NOT NULL,
    user_inputs_json LONGTEXT NOT NULL,
    model_answers_json LONGTEXT NOT NULL,
    image_paths_json LONGTEXT NOT NULL,
    step_logs_json LONGTEXT NOT NULL,
    created_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    updated_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6)
        ON UPDATE CURRENT_TIMESTAMP(6),
    PRIMARY KEY (conversation_id)
) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
"""

AGENT_LOG_SCHEMA = """
CREATE TABLE IF NOT EXISTS agent_log (
    conversation_id VARCHAR(191) NOT NULL,
    step_index INT UNSIGNED NOT NULL,
    user_input LONGTEXT NOT NULL,
    user_input_at VARCHAR(40) NOT NULL,
    router_input_json LONGTEXT NOT NULL,
    router_output_at VARCHAR(40) NOT NULL,
    router_output_json LONGTEXT NOT NULL,
    function_results_json LONGTEXT NOT NULL,
    answer_input_json LONGTEXT NOT NULL,
    answer_output_at VARCHAR(40) NOT NULL,
    answer_output LONGTEXT NOT NULL,
    created_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (conversation_id, step_index)
) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
"""

CONVERSATION_COLUMNS = """
conversation_id,
messages_json,
user_inputs_json,
model_answers_json,
image_paths_json,
step_logs_json,
created_at,
updated_at
"""


class ChatRequest(BaseModel):
    """Single chat turn sent from the frontend."""

    conversation_id: str = Field(min_length=1)
    content: str = Field(min_length=1)


def now_iso() -> str:
    return datetime.now(UTC).isoformat()


def database_password() -> str:
    password = os.environ.get("BATTERY_DB_PASSWORD")
    if password is None:
        password = os.environ.get("MYSQL_PASSWORD")
    if password is None:
        raise RuntimeError("Set BATTERY_DB_PASSWORD before starting the backend.")
    return password


def database_connection() -> pymysql.Connection:
    return pymysql.connect(
        host=os.environ.get("BATTERY_DB_HOST", "localhost"),
        port=int(os.environ.get("BATTERY_DB_PORT", "3306")),
        user=os.environ.get("BATTERY_DB_USER", "admin"),
        password=database_password(),
        database=os.environ.get("BATTERY_DB_NAME", "battery"),
        charset="utf8mb4",
        cursorclass=DictCursor,
        autocommit=False,
        init_command="SET time_zone = '+00:00'",
    )


def ensure_schema() -> None:
    with database_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(CONVERSATIONS_SCHEMA)
            cursor.execute(AGENT_LOG_SCHEMA)
        connection.commit()


@asynccontextmanager
async def lifespan(_: FastAPI):
    ensure_schema()
    yield


app = FastAPI(title="电池 Agent 接口", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.mount("/images", StaticFiles(directory=IMAGES_DIR), name="images")


def empty_export(conversation_id: str) -> dict[str, str]:
    return {
        "conversation_id": conversation_id,
        "messages_json": "[]",
        "user_inputs_json": "[]",
        "model_answers_json": "[]",
        "image_paths_json": "[]",
        "step_logs_json": "[]",
    }


def json_list(value: Any, field_name: str) -> list[Any]:
    if value in (None, ""):
        return []
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{field_name} must contain JSON list text.") from exc
    if not isinstance(value, list):
        raise ValueError(f"{field_name} must be a list.")
    return value


def compact_title(text: str) -> str:
    compact_text = " ".join(text.split())
    return compact_text[:36] or DEFAULT_TITLE


def iso_timestamp(value: Any) -> str:
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=UTC)
        return value.isoformat()
    if isinstance(value, str):
        return value
    return now_iso()


def row_title(row: dict[str, Any]) -> str:
    user_inputs = json_list(row.get("user_inputs_json"), "user_inputs_json")
    if not user_inputs:
        return DEFAULT_TITLE
    return compact_title(str(user_inputs[0]))


def row_step_logs(row: dict[str, Any]) -> list[dict[str, Any]]:
    step_logs = json_list(row.get("step_logs_json"), "step_logs_json")
    return [step_log for step_log in step_logs if isinstance(step_log, dict)]


def conversation_summary(row: dict[str, Any]) -> dict[str, Any]:
    step_logs = row_step_logs(row)
    return {
        "id": row["conversation_id"],
        "title": row_title(row),
        "created_at": iso_timestamp(row.get("created_at")),
        "updated_at": iso_timestamp(row.get("updated_at")),
        "message_count": len(step_logs) * 2,
    }


def insert_conversation(conversation_id: str) -> None:
    exported_info = empty_export(conversation_id)
    with database_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO conversations (
                    conversation_id,
                    messages_json,
                    user_inputs_json,
                    model_answers_json,
                    image_paths_json,
                    step_logs_json
                )
                VALUES (%s, %s, %s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE conversation_id = conversation_id
                """,
                (
                    exported_info["conversation_id"],
                    exported_info["messages_json"],
                    exported_info["user_inputs_json"],
                    exported_info["model_answers_json"],
                    exported_info["image_paths_json"],
                    exported_info["step_logs_json"],
                ),
            )
        connection.commit()


def fetch_conversation(conversation_id: str) -> dict[str, Any] | None:
    with database_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                f"""
                SELECT {CONVERSATION_COLUMNS}
                FROM conversations
                WHERE conversation_id = %s
                """,
                (conversation_id,),
            )
            return cursor.fetchone()


def fetch_conversations() -> list[dict[str, Any]]:
    with database_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                f"""
                SELECT {CONVERSATION_COLUMNS}
                FROM conversations
                ORDER BY updated_at DESC
                """
            )
            return list(cursor.fetchall())


def remove_conversation(conversation_id: str) -> bool:
    with database_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "DELETE FROM agent_log WHERE conversation_id = %s",
                (conversation_id,),
            )
            deleted_count = cursor.execute(
                "DELETE FROM conversations WHERE conversation_id = %s",
                (conversation_id,),
            )
        connection.commit()
    return bool(deleted_count)


def save_system(system: BatteryAgentSystem) -> None:
    exported_info = system.export()
    last_step = system.step_logs[-1] if system.step_logs else None
    with database_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO conversations (
                    conversation_id,
                    messages_json,
                    user_inputs_json,
                    model_answers_json,
                    image_paths_json,
                    step_logs_json
                )
                VALUES (%s, %s, %s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE
                    messages_json = VALUES(messages_json),
                    user_inputs_json = VALUES(user_inputs_json),
                    model_answers_json = VALUES(model_answers_json),
                    image_paths_json = VALUES(image_paths_json),
                    step_logs_json = VALUES(step_logs_json)
                """,
                (
                    exported_info["conversation_id"],
                    exported_info["messages_json"],
                    exported_info["user_inputs_json"],
                    exported_info["model_answers_json"],
                    exported_info["image_paths_json"],
                    exported_info["step_logs_json"],
                ),
            )
            if last_step is not None:
                cursor.execute(
                    """
                    INSERT INTO agent_log (
                        conversation_id,
                        step_index,
                        user_input,
                        user_input_at,
                        router_input_json,
                        router_output_at,
                        router_output_json,
                        function_results_json,
                        answer_input_json,
                        answer_output_at,
                        answer_output
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON DUPLICATE KEY UPDATE
                        user_input = VALUES(user_input),
                        user_input_at = VALUES(user_input_at),
                        router_input_json = VALUES(router_input_json),
                        router_output_at = VALUES(router_output_at),
                        router_output_json = VALUES(router_output_json),
                        function_results_json = VALUES(function_results_json),
                        answer_input_json = VALUES(answer_input_json),
                        answer_output_at = VALUES(answer_output_at),
                        answer_output = VALUES(answer_output)
                    """,
                    (
                        last_step["conversation_id"],
                        last_step["step_index"],
                        last_step["user_input"],
                        last_step["user_input_at"],
                        last_step["router_input_json"],
                        last_step["router_output_at"],
                        last_step["router_output_json"],
                        last_step["function_results_json"],
                        last_step["answer_input_json"],
                        last_step["answer_output_at"],
                        last_step["answer_output"],
                    ),
                )
        connection.commit()


def load_system(row: dict[str, Any]) -> BatteryAgentSystem:
    return BatteryAgentSystem.from_export(row)


def json_text(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, default=str)


def message_id(conversation_id: str, step_index: Any, role: str) -> str:
    return f"msg_{conversation_id}_{step_index}_{role}"


def page_locator(metadata: dict[str, Any]) -> str:
    page = metadata.get("page")
    page_end = metadata.get("page_end")
    if page is None:
        return "本地文献库"
    if page_end is not None and page_end != page:
        return f"页 {page}-{page_end}"
    return f"页 {page}"


def reference_id(source: str, page: Any, content: str) -> str:
    key = f"{source}:{page}:{content}".encode("utf-8")
    return f"ref_{hashlib.sha1(key).hexdigest()[:12]}"


def rag_references(
    documents: Any,
    seen: set[tuple[str, Any, str]],
) -> list[dict[str, Any]]:
    if not isinstance(documents, list):
        return []

    references = []
    for document in documents:
        if not isinstance(document, dict):
            continue

        content = str(document.get("content", "")).strip()
        metadata = document.get("metadata", {})
        if not content or not isinstance(metadata, dict):
            continue

        source = str(metadata.get("source", "")).strip()
        page = metadata.get("page")
        dedupe_key = (source, page, content)
        if dedupe_key in seen:
            continue
        seen.add(dedupe_key)

        source_name = Path(source).name if source else "本地文献片段"
        references.append(
            {
                "id": reference_id(source, page, content),
                "title": source_name,
                "source": source,
                "locator": page_locator(metadata),
                "excerpt": content,
                "page": page,
                "page_end": metadata.get("page_end"),
                "section": metadata.get("section"),
                "topic": metadata.get("topic"),
            }
        )
    return references


def model_image(result: dict[str, Any]) -> dict[str, str] | None:
    image_path = result.get("result")
    if not isinstance(image_path, str) or not image_path.strip():
        return None

    normalized_path = Path(image_path)
    if normalized_path.is_absolute():
        try:
            normalized_path = normalized_path.relative_to(ROOT_DIR)
        except ValueError:
            return None
    if not normalized_path.parts or normalized_path.parts[0] != "images":
        return None

    arguments = result.get("arguments", {})
    range_label = ""
    if isinstance(arguments, dict) and arguments.get("range_tuple"):
        range_label = f" {arguments['range_tuple']}"
    return {
        "url": f"/{normalized_path.as_posix()}",
        "caption": f"SOH 预测曲线{range_label}",
    }


def result_payload(function_results: list[Any]) -> dict[str, Any]:
    images = []
    references = []
    metrics = []
    seen_references: set[tuple[str, Any, str]] = set()

    for function_result in function_results:
        if not isinstance(function_result, dict) or "error" in function_result:
            continue

        func_name = function_result.get("func_name")
        if func_name == "model_plot":
            image = model_image(function_result)
            if image is not None:
                images.append(image)
            continue

        if func_name == "rag_search":
            references.extend(
                rag_references(function_result.get("result"), seen_references)
            )
            continue

        if func_name == "model_predict":
            arguments = function_result.get("arguments", {})
            index = arguments.get("index") if isinstance(arguments, dict) else None
            metrics.append(
                {
                    "label": f"第 {index} 周期预测 SOH" if index else "预测 SOH",
                    "value": function_result.get("result"),
                }
            )

    payload: dict[str, Any] = {}
    if images:
        payload["images"] = images
    if references:
        for citation_index, reference in enumerate(references, start=1):
            reference["citation_index"] = citation_index
        payload["references"] = references
    if metrics:
        payload["prediction"] = {
            "model": "SOHModel",
            "metrics": metrics,
        }
    return payload


def step_function_results(step_log: dict[str, Any]) -> list[Any]:
    return json_list(
        step_log.get("function_results_json"),
        "function_results_json",
    )


def user_message(step_log: dict[str, Any]) -> dict[str, Any]:
    message = {
        "id": message_id(
            str(step_log.get("conversation_id", "conversation")),
            step_log.get("step_index", "step"),
            "user",
        ),
        "role": "user",
        "created_at": step_log.get("user_input_at", now_iso()),
        "content": str(step_log.get("user_input", "")),
    }
    attachments = json_list(
        step_log.get("user_attachments_json"),
        "user_attachments_json",
    )
    if attachments:
        message["attachments"] = attachments
    return message


def assistant_message(step_log: dict[str, Any]) -> dict[str, Any]:
    message = {
        "id": message_id(
            str(step_log.get("conversation_id", "conversation")),
            step_log.get("step_index", "step"),
            "assistant",
        ),
        "role": "assistant",
        "created_at": step_log.get("answer_output_at", now_iso()),
        "content": str(step_log.get("answer_output", "")),
    }
    message.update(result_payload(step_function_results(step_log)))
    return message


def frontend_messages(row: dict[str, Any]) -> list[dict[str, Any]]:
    messages = []
    for step_log in row_step_logs(row):
        messages.extend([user_message(step_log), assistant_message(step_log)])
    return messages


def fit_uploaded_csv(
    filename: str,
    raw_csv: bytes,
) -> tuple[str, list[dict[str, Any]], dict[str, Any]]:
    with tempfile.TemporaryDirectory(prefix="battery_csv_") as temp_dir:
        csv_path = Path(temp_dir) / "uploaded.csv"
        csv_path.write_bytes(raw_csv)
        model = SOHModel(csv_path)

    plot_path = IMAGES_DIR / f"uploaded_soh_{uuid4().hex}.png"
    max_cycle = max(1000, int(max(model.cycle_index)))
    labelled_cycles = [500, 1000]
    model.plot(
        plot_path,
        max_cycle=max_cycle,
        label_cycles=labelled_cycles,
    )
    prediction_500, prediction_1000 = model.predict(labelled_cycles)
    relative_plot_path = plot_path.relative_to(ROOT_DIR).as_posix()
    function_results = [
        {
            "func_name": "model_predict",
            "arguments": {"index": "500", "source": filename},
            "result": float(prediction_500),
        },
        {
            "func_name": "model_predict",
            "arguments": {"index": "1000", "source": filename},
            "result": float(prediction_1000),
        },
        {
            "func_name": "model_plot",
            "arguments": {
                "range_tuple": f"(1, {max_cycle})",
                "labelled_points": str(labelled_cycles),
                "source": filename,
            },
            "result": relative_plot_path,
        },
    ]
    prediction = {
        "filename": filename,
        "training_rows": int(model.training_rows),
        "fit_mse": float(model.params["mse"]),
        "image_path": relative_plot_path,
    }
    answer = (
        f"{filename} 的 SOH 预测已完成。"
        "预测值和完整曲线见下方。"
    )
    return answer, function_results, prediction


def append_upload_step(
    system: BatteryAgentSystem,
    filename: str,
    answer: str,
    function_results: list[dict[str, Any]],
    prediction: dict[str, Any],
) -> dict[str, Any]:
    user_text = f"已上传 CSV：{filename}"
    input_at = now_iso()
    answer_at = now_iso()
    route = {
        "func_list": [
            {
                "func_name": "uploaded_csv_soh",
                "filename": filename,
            }
        ]
    }
    answer_input = {
        "user_messages": [*system.messages, {"role": "user", "content": user_text}],
        "route": route,
        "function_results": function_results,
    }
    system.user_inputs.append(user_text)
    system.model_answers.append(answer)
    system.messages.extend(
        [
            {"role": "user", "content": user_text},
            {"role": "assistant", "content": answer},
        ]
    )
    system.image_paths.extend(
        str(function_result["result"])
        for function_result in function_results
        if function_result.get("func_name") == "model_plot"
    )
    step_log = {
        "conversation_id": system.conversation_id,
        "step_index": len(system.step_logs) + 1,
        "user_input": user_text,
        "user_input_at": input_at,
        "user_attachments_json": json_text(
            [{"name": filename, "type": "text/csv"}]
        ),
        "router_input_json": json_text([]),
        "router_output_at": input_at,
        "router_output_json": json_text(route),
        "function_results_json": json_text(function_results),
        "answer_input_json": json_text(answer_input),
        "answer_output_at": answer_at,
        "answer_output": answer,
        "upload_prediction_json": json_text(prediction),
    }
    system.step_logs.append(step_log)
    return step_log


def get_row_or_404(conversation_id: str) -> dict[str, Any]:
    row = fetch_conversation(conversation_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return row


def database_http_error(exc: Exception) -> HTTPException:
    return HTTPException(status_code=503, detail=f"数据库访问失败：{exc}")


@app.get("/api/health")
def health() -> dict[str, str]:
    try:
        with database_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                cursor.fetchone()
    except (RuntimeError, pymysql.MySQLError) as exc:
        raise database_http_error(exc) from exc
    return {"status": "ok"}


@app.get("/api/conversations")
def list_conversations() -> dict[str, list[dict[str, Any]]]:
    try:
        rows = fetch_conversations()
        return {"conversations": [conversation_summary(row) for row in rows]}
    except (RuntimeError, ValueError, pymysql.MySQLError) as exc:
        raise database_http_error(exc) from exc


@app.post("/api/conversations")
def create_conversation() -> dict[str, Any]:
    conversation_id = f"conv_{uuid4().hex}"
    try:
        insert_conversation(conversation_id)
        row = get_row_or_404(conversation_id)
        return {
            "conversation": conversation_summary(row),
            "messages": [],
        }
    except (RuntimeError, ValueError, pymysql.MySQLError) as exc:
        raise database_http_error(exc) from exc


@app.get("/api/conversations/{conversation_id}")
def read_conversation(conversation_id: str) -> dict[str, Any]:
    try:
        row = get_row_or_404(conversation_id)
        return {
            "conversation": conversation_summary(row),
            "messages": frontend_messages(row),
        }
    except HTTPException:
        raise
    except (RuntimeError, ValueError, pymysql.MySQLError) as exc:
        raise database_http_error(exc) from exc


@app.delete("/api/conversations/{conversation_id}")
def delete_conversation(conversation_id: str) -> dict[str, str]:
    try:
        if not remove_conversation(conversation_id):
            raise HTTPException(status_code=404, detail="Conversation not found.")
        return {"deleted_conversation_id": conversation_id}
    except HTTPException:
        raise
    except (RuntimeError, pymysql.MySQLError) as exc:
        raise database_http_error(exc) from exc


@app.post("/api/chat")
def chat(request: ChatRequest) -> dict[str, Any]:
    user_text = request.content.strip()
    if not user_text:
        raise HTTPException(status_code=422, detail="消息内容不能为空。")

    try:
        row = fetch_conversation(request.conversation_id)
        if row is None:
            insert_conversation(request.conversation_id)
            row = get_row_or_404(request.conversation_id)

        system = load_system(row)
        system.output(user_text)
        save_system(system)
        saved_row = get_row_or_404(request.conversation_id)
        return {
            "conversation": conversation_summary(saved_row),
            "message": assistant_message(system.step_logs[-1]),
        }
    except HTTPException:
        raise
    except (RuntimeError, ValueError, pymysql.MySQLError) as exc:
        raise database_http_error(exc) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Agent 调用失败：{exc}") from exc


@app.post("/api/upload")
async def upload_csv(
    conversation_id: str = Form(...),
    file: UploadFile = File(...),
) -> dict[str, Any]:
    filename = Path(file.filename or "battery_data.csv").name
    if Path(filename).suffix.casefold() != ".csv":
        raise HTTPException(status_code=400, detail="请上传 CSV 文件。")

    raw_csv = await file.read()
    await file.close()
    if not raw_csv:
        raise HTTPException(status_code=400, detail="CSV 文件为空。")
    if len(raw_csv) > 8 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="CSV 文件不能超过 8 MB。")

    try:
        row = fetch_conversation(conversation_id)
        if row is None:
            insert_conversation(conversation_id)
            row = get_row_or_404(conversation_id)

        answer, function_results, prediction = fit_uploaded_csv(filename, raw_csv)
        system = load_system(row)
        step_log = append_upload_step(
            system,
            filename,
            answer,
            function_results,
            prediction,
        )
        save_system(system)
        saved_row = get_row_or_404(conversation_id)
        return {
            "conversation": conversation_summary(saved_row),
            "message": assistant_message(step_log),
        }
    except HTTPException:
        raise
    except (RuntimeError, pymysql.MySQLError) as exc:
        raise database_http_error(exc) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"CSV SOH 预测失败：{exc}") from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"CSV 处理失败：{exc}") from exc


app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
