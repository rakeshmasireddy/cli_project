from __future__ import annotations

import json
from typing import Any, Optional

from anthropic import Anthropic
from anthropic.types import Message
from openai import OpenAI


class LLMService:
    def __init__(self, provider: str, model: str):
        self.provider = provider.lower().strip()
        self.model = model

        if self.provider == "anthropic":
            self.client = Anthropic()
        elif self.provider == "openai":
            self.client = OpenAI()
        else:
            raise ValueError(
                "Unsupported LLM provider. Use 'anthropic' or 'openai'."
            )

    def add_user_message(self, messages: list[dict[str, Any]], message: Any):
        if self.provider == "openai" and isinstance(message, list):
            messages.extend(message)
            return

        if self.provider == "anthropic" and isinstance(message, Message):
            messages.append({"role": "user", "content": message.content})
            return

        messages.append({"role": "user", "content": message})

    def add_assistant_message(
        self, messages: list[dict[str, Any]], message: Any
    ):
        if self.provider == "anthropic":
            content = message.content if isinstance(message, Message) else message
            messages.append({"role": "assistant", "content": content})
            return

        if self.provider == "openai":
            assistant_message: dict[str, Any] = {
                "role": "assistant",
                "content": message.get("text", "") or "",
            }
            tool_calls = message.get("tool_calls", [])
            if tool_calls:
                assistant_message["tool_calls"] = tool_calls
            messages.append(assistant_message)
            return

        messages.append({"role": "assistant", "content": str(message)})

    def text_from_message(self, message: Any) -> str:
        if self.provider == "anthropic":
            return "\n".join(
                [block.text for block in message.content if block.type == "text"]
            )

        if self.provider == "openai":
            return message.get("text", "") or ""

        return ""

    def has_tool_calls(self, message: Any) -> bool:
        if self.provider == "anthropic":
            return getattr(message, "stop_reason", None) == "tool_use"

        if self.provider == "openai":
            return bool(message.get("tool_calls"))

        return False

    def chat(
        self,
        messages: list[dict[str, Any]],
        system: Optional[str] = None,
        temperature: float = 1.0,
        stop_sequences: Optional[list[str]] = None,
        tools: Optional[list[dict[str, Any]]] = None,
        thinking: bool = False,
        thinking_budget: int = 1024,
    ) -> Any:
        if self.provider == "anthropic":
            params: dict[str, Any] = {
                "model": self.model,
                "max_tokens": 8000,
                "messages": messages,
                "temperature": temperature,
                "stop_sequences": stop_sequences or [],
            }

            if thinking:
                params["thinking"] = {
                    "type": "enabled",
                    "budget_tokens": thinking_budget,
                }

            if tools:
                params["tools"] = tools

            if system:
                params["system"] = system

            return self.client.messages.create(**params)

        if self.provider == "openai":
            params = {
                "model": self.model,
                "messages": messages,
                "temperature": temperature,
            }

            if tools:
                params["tools"] = tools

            response = self.client.chat.completions.create(**params)
            choice = response.choices[0]
            msg = choice.message

            tool_calls = []
            for tc in msg.tool_calls or []:
                parsed_arguments: Any = {}
                if tc.function.arguments:
                    try:
                        parsed_arguments = json.loads(tc.function.arguments)
                    except json.JSONDecodeError:
                        parsed_arguments = {}

                tool_calls.append(
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments or "{}",
                        },
                        "name": tc.function.name,
                        "input": parsed_arguments,
                    }
                )

            return {
                "text": msg.content or "",
                "finish_reason": choice.finish_reason,
                "tool_calls": tool_calls,
            }

        raise ValueError("Unsupported provider")