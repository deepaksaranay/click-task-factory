"""LLM backends.

* ``anthropic``: Anthropic Messages API (ANTHROPIC_API_KEY, optional ANTHROPIC_MODEL)
* ``openai``:    OpenAI Chat Completions API (OPENAI_API_KEY, optional OPENAI_MODEL)
* ``replay``:    no network; replays recorded model outputs from ``generations/``.
  Use it to reproduce the submitted sample tasks exactly and to let judges run
  the pipeline without API keys.

API keys are only ever read from environment variables.
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path


class LLMError(RuntimeError):
    pass


def extract_json(text: str):
    """Pull the first JSON object or array out of a model response."""
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fence:
        text = fence.group(1)
    start = min((i for i in (text.find("{"), text.find("[")) if i != -1), default=-1)
    if start == -1:
        raise LLMError("No JSON found in model output")
    decoder = json.JSONDecoder()
    obj, _ = decoder.raw_decode(text[start:])
    return obj


class Backend:
    name = "base"
    model = "unknown"

    def complete(self, system: str, prompt: str, max_tokens: int = 16000) -> str:
        raise NotImplementedError

    def complete_json(self, system: str, prompt: str, max_tokens: int = 16000):
        last = None
        for attempt in range(3):
            text = self.complete(system, prompt, max_tokens)
            try:
                return extract_json(text)
            except (LLMError, ValueError) as e:
                last = e
                prompt += "\n\nYour previous answer was not valid JSON. Reply with JSON only."
        raise LLMError(f"Model did not return valid JSON: {last}")


def _post(url: str, headers: dict, body: dict, timeout: int = 600) -> dict:
    data = json.dumps(body).encode()
    for attempt in range(4):
        req = urllib.request.Request(url, data=data, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read())
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 529) and attempt < 3:
                time.sleep(2 ** attempt * 5)
                continue
            raise LLMError(f"HTTP {e.code}: {e.read()[:500]!r}") from e
    raise LLMError("unreachable")


class AnthropicBackend(Backend):
    name = "anthropic"

    def __init__(self, model: str | None = None):
        self.key = os.environ.get("ANTHROPIC_API_KEY")
        if not self.key:
            raise LLMError("ANTHROPIC_API_KEY is not set")
        self.model = model or os.environ.get("ANTHROPIC_MODEL", "claude-opus-5-5")

    def complete(self, system: str, prompt: str, max_tokens: int = 16000) -> str:
        out = _post(
            "https://api.anthropic.com/v1/messages",
            {"x-api-key": self.key, "anthropic-version": "2023-06-01",
             "content-type": "application/json"},
            {"model": self.model, "max_tokens": max_tokens, "system": system,
             "messages": [{"role": "user", "content": prompt}]},
        )
        return "".join(b.get("text", "") for b in out.get("content", []))


class OpenAIBackend(Backend):
    name = "openai"

    def __init__(self, model: str | None = None):
        self.key = os.environ.get("OPENAI_API_KEY")
        if not self.key:
            raise LLMError("OPENAI_API_KEY is not set")
        self.model = model or os.environ.get("OPENAI_MODEL", "gpt-4.1")

    def complete(self, system: str, prompt: str, max_tokens: int = 16000) -> str:
        out = _post(
            "https://api.openai.com/v1/chat/completions",
            {"authorization": f"Bearer {self.key}", "content-type": "application/json"},
            {"model": self.model, "max_completion_tokens": max_tokens,
             "messages": [{"role": "system", "content": system},
                          {"role": "user", "content": prompt}]},
        )
        return out["choices"][0]["message"]["content"]


class ReplayBackend(Backend):
    """Serves recorded outputs from ``generations/<repo>/``."""

    name = "replay"

    def __init__(self, generations_dir: Path):
        self.dir = generations_dir
        meta = self.dir / "generation_meta.json"
        self.model = (json.loads(meta.read_text())["model"]
                      if meta.exists() else "recorded")

    def complete(self, system: str, prompt: str, max_tokens: int = 16000) -> str:
        raise LLMError("Replay backend serves recorded artefacts only")


def get_backend(name: str, generations_dir: Path, model: str | None = None) -> Backend:
    if name == "auto":
        if os.environ.get("ANTHROPIC_API_KEY"):
            name = "anthropic"
        elif os.environ.get("OPENAI_API_KEY"):
            name = "openai"
        else:
            name = "replay"
    if name == "anthropic":
        return AnthropicBackend(model)
    if name == "openai":
        return OpenAIBackend(model)
    if name == "replay":
        return ReplayBackend(generations_dir)
    raise LLMError(f"Unknown backend {name}")
