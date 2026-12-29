"""Request-local translation between MCP names and Chat Completions names."""

import re
from collections.abc import Iterable
from copy import deepcopy
from hashlib import sha256

from openai.types.chat import ChatCompletionMessageParam


class OpenAIToolNames:
    def __init__(self, names: Iterable[str]) -> None:
        originals = sorted(set(names))
        self.to_wire = {
            name: name for name in originals if re.fullmatch(r"[A-Za-z0-9_-]{1,64}", name)
        }
        reserved = set(self.to_wire)
        for name in originals:
            if name in self.to_wire:
                continue
            stem = re.sub(r"[^A-Za-z0-9_-]", "_", name)[:47]
            counter = 0
            while True:
                digest = sha256(f"{name}:{counter}".encode()).hexdigest()[:16]
                alias = f"{stem}_{digest}"
                if alias not in reserved:
                    break
                counter += 1
            self.to_wire[name] = alias
            reserved.add(alias)
        self.to_original = {alias: name for name, alias in self.to_wire.items()}

    @staticmethod
    def history_names(messages: list[ChatCompletionMessageParam]) -> list[str]:
        return [
            call["function"]["name"]
            for message in messages
            if message["role"] == "assistant"
            for call in message.get("tool_calls") or []
            if call["type"] == "function"
        ]

    def translate_history(
        self, messages: list[ChatCompletionMessageParam], *, restore: bool = False
    ) -> list[ChatCompletionMessageParam]:
        translated = deepcopy(messages)
        mapping = self.to_original if restore else self.to_wire
        for message in translated:
            if message["role"] != "assistant":
                continue
            for call in message.get("tool_calls") or []:
                if call["type"] == "function":
                    name = call["function"]["name"]
                    call["function"]["name"] = mapping.get(name, name)
        return translated
