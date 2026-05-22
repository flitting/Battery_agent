"""Answer agent that summarizes routed battery function results."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from agents.battery_llm import BatteryLlm


ANSWER_SKILL_PATH = Path(__file__).resolve().parent / "skills" / "answer" / "SKILL.md"


class AnswerAgent:
    """Summarize routed function results with the answer skill."""

    def __init__(
        self,
        llm: BatteryLlm | None = None,
        skill_path: Path = ANSWER_SKILL_PATH,
    ) -> None:
        self.skill_path = Path(skill_path)
        self.llm = llm or BatteryLlm(
            system_prompt=self.skill_path.read_text(encoding="utf-8"),
            prompt_template="{user_message}",
        )

    def answer(
        self,
        user_messages: list[dict[str, Any]],
        route: str | dict[str, Any],
        function_results: list[dict[str, Any]],
    ) -> str:
        """Answer with conversation history and precomputed function results."""
        route_payload = self._route_payload(route)
        answer_messages = self._answer_messages(
            user_messages,
            route_payload,
            function_results,
        )
        return self.llm.output(answer_messages)

    @staticmethod
    def _route_payload(route: str | dict[str, Any]) -> dict[str, Any]:
        if isinstance(route, str):
            route = json.loads(route)
        if not isinstance(route, dict) or not isinstance(route.get("func_list"), list):
            raise ValueError("route must be a JSON object with func_list.")
        return route

    @staticmethod
    def _answer_messages(
        user_messages: list[dict[str, Any]],
        route: dict[str, Any],
        function_results: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        if not isinstance(user_messages, list) or not user_messages:
            raise ValueError("user_messages must be a non-empty message list.")

        answer_messages = []
        for index, message in enumerate(user_messages):
            if not isinstance(message, dict):
                raise ValueError(f"Message {index} must be an object.")
            answer_messages.append(dict(message))

        for message in reversed(answer_messages):
            if message.get("role") != "user" or "content" not in message:
                continue

            message["content"] = json.dumps(
                {
                    "user_question": message["content"],
                    "route": route,
                    "function_results": function_results,
                },
                ensure_ascii=False,
                default=str,
            )
            return answer_messages

        raise ValueError("user_messages must contain at least one user message.")


if __name__ == "__main__":
    test_messages = [{"role": "user", "content": "电池的结构是怎样的"}]
    test_route = {
        "func_list": [
            {
            "func_name": "rag_search",
            "searched_str": "电池结构 包含 正极 负极 隔膜 电解液 集流体 结构示意 文献"
            }
        ]
}
    test_answer = AnswerAgent().answer(test_messages, test_route, [])
    print(test_answer)
