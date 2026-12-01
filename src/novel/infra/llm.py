"""Explicit provider boundary; callers provide only scoped plain observations."""

from __future__ import annotations

import json
import re

from openai import OpenAI


def clean_output(raw: str) -> str:
    text = raw.split("</think>")[-1].strip()
    if text.startswith("```"):
        text = re.sub(r"^```[^\n]*\n", "", text)
        text = re.sub(r"\n?```\s*$", "", text)
    return text.strip()


class LLM:
    def __init__(
        self,
        model: str = "gpt-5.6-luna",
        provider: str = "responses",
        base_url: str | None = None,
        api_key: str | None = None,
    ):
        if provider not in {"responses", "local"}:
            raise ValueError("provider must be responses or local")
        self.model, self.provider = model, provider
        self.base_url, self.api_key = base_url, api_key

    def complete(self, prefix: str, payload: object, max_tokens: int = 4096) -> str:
        # Prefix is stable between rounds. Dynamic facts follow in a separate input.
        suffix = payload if isinstance(payload, str) else json.dumps(payload, sort_keys=True, ensure_ascii=False)
        options = {"timeout": 120.0, "max_retries": 0}
        if self.base_url:
            options["base_url"] = self.base_url
        if self.api_key:
            options["api_key"] = self.api_key
        elif self.provider == "local":
            options["api_key"] = "local"
        with OpenAI(**options) as client:
            if self.provider == "responses":
                parts = []
                with client.responses.stream(
                    model=self.model,
                    instructions=prefix,
                    input=suffix,
                    max_output_tokens=max_tokens,
                    reasoning={"effort": "low"},
                    store=False,
                ) as stream:
                    for event in stream:
                        if event.type == "response.output_text.delta":
                            parts.append(event.delta)
                    if stream.get_final_response().status != "completed":
                        raise RuntimeError("incomplete provider response")
                return clean_output("".join(parts))
            parts = []
            with client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": prefix},
                    {"role": "user", "content": suffix},
                ],
                max_tokens=max_tokens,
                temperature=0.8,
                stream=True,
            ) as stream:
                for chunk in stream:
                    if not chunk.choices:
                        continue
                    choice = chunk.choices[0]
                    if getattr(choice, "finish_reason", None) == "length":
                        raise RuntimeError(
                            "local provider response truncated at token limit"
                        )
                    if choice.delta.content:
                        parts.append(choice.delta.content)
            return clean_output("".join(parts))

    def complete_json(
        self, prefix: str, payload: object, max_tokens: int = 4096
    ) -> dict:
        value = json.loads(self.complete(prefix, payload, max_tokens))
        if not isinstance(value, dict):
            raise TypeError("expected JSON object")
        return value
