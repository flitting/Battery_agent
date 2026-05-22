"""OpenAI wrapper for battery chat requests."""

import json
from typing import Any
from typing import cast

from get_key import get_key
from openai import OpenAI


DEFAULT_MODEL = "gpt-5.4-nano"

# test prompt
system_prompt = "system prompt example"
prompt_template = "instructions and {user_message}"


class BatteryLlm:
    """Generate an answer from JSON-formatted chat messages."""

    def __init__(
        self,
        client: OpenAI | None = None,
        model: str = DEFAULT_MODEL,
        system_prompt: str = system_prompt,
        prompt_template: str = prompt_template,
    ) -> None:
        self.client = client or OpenAI(api_key=get_key())
        self.model = model
        self.system_prompt = system_prompt
        self.prompt_template = prompt_template

    def output(self, user_messages: str | dict[str, Any] | list[dict[str, Any]]) -> str:
        """Return the model output for a JSON chat payload."""
        prepared_messages = self.prepare_messages(user_messages)

        response = self.client.responses.create(
            model=self.model,
            input=cast(
                Any,
                [
                    {"role": "system", "content": self.system_prompt},
                    *prepared_messages,
                ],
            ),
        )
        return response.output_text

    def prepare_messages(
        self,
        user_messages: str | dict[str, Any] | list[dict[str, Any]],
    ) -> list[dict[str, str]]:
        """Validate messages and template the latest user turn."""
        messages = self._parse_messages(user_messages)

        for message in reversed(messages):
            if message["role"] == "user":
                message["content"] = self.prompt_template.format(
                    user_message=message["content"]
                )
                return messages

        raise ValueError("The JSON payload must contain at least one user message.")

    def _parse_messages(
        self,
        user_messages: str | dict[str, Any] | list[dict[str, Any]],
    ) -> list[dict[str, str]]:
        parsed_messages: Any = user_messages
        if isinstance(parsed_messages, str):
            try:
                parsed_messages = json.loads(parsed_messages)
            except json.JSONDecodeError as exc:
                raise ValueError("user_messages must be valid JSON.") from exc

        if isinstance(parsed_messages, dict):
            parsed_messages = parsed_messages.get("messages", [parsed_messages])

        if not isinstance(parsed_messages, list) or not parsed_messages:
            raise ValueError("user_messages must be a non-empty JSON message list.")

        messages = []
        for index, message in enumerate(parsed_messages):
            if not isinstance(message, dict):
                raise ValueError(f"Message {index} must be a JSON object.")

            role = message.get("role")
            if not isinstance(role, str) or not role:
                raise ValueError(f"Message {index} must have a string role.")
            if "content" not in message:
                raise ValueError(f"Message {index} must have content.")

            messages.append(
                {
                    "role": role,
                    "content": self._content_to_text(message["content"]),
                }
            )

        return messages

    @staticmethod
    def _content_to_text(content: Any) -> str:
        if isinstance(content, str):
            return content

        try:
            return json.dumps(content, ensure_ascii=False)
        except (TypeError, ValueError) as exc:
            raise ValueError("Message content must be JSON serializable.") from exc


if __name__ == "__main__":
    messages = [{"role": "user","content":"Hi, gpt, tell me your name."}]
    llm = BatteryLlm()
    test_output = llm.output(messages)
    print(test_output)
