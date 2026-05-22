"""LLM router that uses the local router skill."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from agents.battery_llm import BatteryLlm


ROUTER_SKILL_PATH = Path(__file__).resolve().parent / "skills" / "router" / "SKILL.md"


class RouterAgent:
    """Route a user message to battery functions with the router skill."""

    def __init__(
        self,
        llm: BatteryLlm | None = None,
        skill_path: Path = ROUTER_SKILL_PATH,
    ) -> None:
        self.skill_path = Path(skill_path)
        self.llm = llm or BatteryLlm(
            system_prompt=self.skill_path.read_text(encoding="utf-8"),
            prompt_template="{user_message}",
        )

    def output(self, user_messages: str | dict[str, Any] | list[dict[str, Any]]) -> str:
        """Return the router model's raw JSON text."""
        if isinstance(user_messages, str):
            user_messages = [{"role": "user", "content": user_messages}]
        return self.llm.output(user_messages)

    def route(
        self,
        user_messages: str | dict[str, Any] | list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Return the router JSON as a dictionary."""
        route = json.loads(self.output(user_messages))
        if not isinstance(route, dict) or not isinstance(route.get("func_list"), list):
            raise ValueError("Router output must be a JSON object with func_list.")
        return route


if __name__ == "__main__":
    test_route = RouterAgent().route("电池的结构是怎样的")
    print(json.dumps(test_route, ensure_ascii=False, indent=2))
