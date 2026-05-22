"""Conversation-scoped orchestration for the battery agents."""

from __future__ import annotations

import json
from copy import deepcopy
from datetime import UTC
from datetime import datetime
from typing import Any

from agents.answer_agent import AnswerAgent
from agents.router_agent import RouterAgent
from SOH_model import model_plot
from SOH_model import model_predict
from vector_db import rag_search


class BatteryAgentSystem:
    """Run router and answer agents for one battery conversation."""

    def __init__(
        self,
        conversation_id: str,
        router_agent: RouterAgent | None = None,
        answer_agent: AnswerAgent | None = None,
    ) -> None:
        if not isinstance(conversation_id, str) or not conversation_id.strip():
            raise ValueError("conversation_id must be a non-empty string.")

        self.conversation_id = conversation_id
        self.router_agent = router_agent or RouterAgent()
        self.answer_agent = answer_agent or AnswerAgent()
        self.messages: list[dict[str, str]] = []
        self.user_inputs: list[str] = []
        self.model_answers: list[str] = []
        self.image_paths: list[str] = []
        self.step_logs: list[dict[str, Any]] = []

    def export(self) -> dict[str, Any]:
        """Export one flat conversation row for database storage."""
        return {
            "conversation_id": self.conversation_id,
            "messages_json": self._json_text(self.messages),
            "user_inputs_json": self._json_text(self.user_inputs),
            "model_answers_json": self._json_text(self.model_answers),
            "image_paths_json": self._json_text(self.image_paths),
            "step_logs_json": self._json_text(self.step_logs),
        }

    @classmethod
    def from_export(
        cls,
        exported_info: dict[str, Any],
        router_agent: RouterAgent | None = None,
        answer_agent: AnswerAgent | None = None,
    ) -> "BatteryAgentSystem":
        """Rebuild a conversation system from exported conversation state."""
        if not isinstance(exported_info, dict):
            raise ValueError("exported_info must be a state object.")
        id = exported_info.get("conversation_id")
        assert id is not None
        system = cls(
            conversation_id=id,
            router_agent=router_agent,
            answer_agent=answer_agent,
        )
        system.messages = cls._exported_json_list(exported_info, "messages")
        system.user_inputs = cls._exported_json_list(exported_info, "user_inputs")
        system.model_answers = cls._exported_json_list(
            exported_info,
            "model_answers",
        )
        system.image_paths = cls._exported_json_list(exported_info, "image_paths")
        system.step_logs = cls._exported_json_list(exported_info, "step_logs")
        return system

    def output(self, user_input: str) -> tuple[str, list[dict[str, Any]]]:
        """Answer one user input and return this step's function results."""
        if not isinstance(user_input, str) or not user_input.strip():
            raise ValueError("user_input must be a non-empty string.")

        user_input_at = self._now_iso()
        self.user_inputs.append(user_input)
        self.messages.append({"role": "user", "content": user_input})

        router_input = deepcopy(self.messages)
        route = self.router_agent.route(router_input)
        router_output_at = self._now_iso()
        function_results = self.execute_functions(route["func_list"])
        answer_input = {
            "user_messages": deepcopy(self.messages),
            "route": deepcopy(route),
            "function_results": deepcopy(function_results),
        }
        answer = self.answer_agent.answer(**answer_input)
        answer_output_at = self._now_iso()

        self.model_answers.append(answer)
        self.messages.append({"role": "assistant", "content": answer})
        self.step_logs.append(
            {
                "conversation_id": self.conversation_id,
                "step_index": len(self.step_logs) + 1,
                "user_input": user_input,
                "user_input_at": user_input_at,
                "router_input_json": self._json_text(router_input),
                "router_output_at": router_output_at,
                "router_output_json": self._json_text(route),
                "function_results_json": self._json_text(function_results),
                "answer_input_json": self._json_text(answer_input),
                "answer_output_at": answer_output_at,
                "answer_output": answer,
            }
        )
        return answer, function_results

    def execute_functions(
        self,
        func_list: list[Any],
    ) -> list[dict[str, Any]]:
        """Run routed functions and collect this step's results."""
        results = []

        for func_call in func_list:
            func_name = self._func_name(func_call)
            arguments = self._arguments(func_call)
            try:
                result = self._execute_function(func_call)
                results.append(
                    {
                        "func_name": func_name,
                        "arguments": arguments,
                        "result": result,
                    }
                )
                self._record_result(func_name, result)
            except Exception as exc:
                results.append(
                    {
                        "func_name": func_name,
                        "arguments": arguments,
                        "error": f"{type(exc).__name__}: {exc}",
                    }
                )

        return results

    def _execute_function(self, func_call: Any) -> Any:
        if not isinstance(func_call, dict):
            raise TypeError("Function call must be an object.")

        func_name = func_call.get("func_name")
        if func_name == "rag_search":
            return rag_search(func_call["searched_str"])
        if func_name == "model_predict":
            return model_predict(func_call["index"])
        if func_name == "model_plot":
            return model_plot(
                func_call["range_tuple"],
                func_call["labelled_points"],
                conversation_id=self.conversation_id,
            )

        raise ValueError(f"Unsupported function: {func_name!r}.")

    def _record_result(
        self,
        func_name: str,
        result: Any,
    ) -> None:
        if func_name == "model_plot":
            self.image_paths.append(str(result))

    @staticmethod
    def _now_iso() -> str:
        return datetime.now(UTC).isoformat()

    @staticmethod
    def _json_text(value: Any) -> str:
        return json.dumps(value, ensure_ascii=False, default=str)

    @staticmethod
    def _func_name(func_call: Any) -> str:
        if isinstance(func_call, dict):
            func_name = func_call.get("func_name")
            if isinstance(func_name, str):
                return func_name
        return "<unknown>"

    @staticmethod
    def _arguments(func_call: Any) -> dict[str, Any]:
        if not isinstance(func_call, dict):
            return {"raw_func_call": func_call}
        return {
            key: value
            for key, value in func_call.items()
            if key != "func_name"
        }

    @staticmethod
    def _exported_json_list(
        exported_info: dict[str, Any],
        field_name: str,
    ) -> list[Any]:
        field_value = exported_info.get(f"{field_name}_json")
        if field_value is None:
            field_value = exported_info.get(field_name, [])
        elif not isinstance(field_value, str):
            raise ValueError(f"{field_name}_json must be JSON text.")
        else:
            try:
                field_value = json.loads(field_value)
            except json.JSONDecodeError as exc:
                raise ValueError(
                    f"{field_name}_json must contain a JSON list."
                ) from exc

        if not isinstance(field_value, list):
            raise ValueError(f"{field_name} must be a list.")
        return deepcopy(field_value)


if __name__ == "__main__":
    system = BatteryAgentSystem(conversation_id="battery_agent_system_smoke")
    test_answer, test_function_results = system.output("电池的结构是怎样的")
    print(test_answer)
    print(f"Function results in this step: {len(test_function_results)}")
    print(system.export())
