"""Minimal Ollama HTTP client used by the LLM SOC agent (local API only)."""
from __future__ import annotations

import os
import time
from dataclasses import dataclass

import requests

DEFAULT_BASE_URL = os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434")


@dataclass
class LLMResponse:
    text: str
    latency_ms: float
    error: str | None = None


class OllamaClient:
    """Chat client for a local Ollama server, with latency measurement."""

    def __init__(self, model: str = "qwen2.5:3b", base_url: str | None = None, timeout: int = 180):
        self.model = model
        self.base_url = (base_url or DEFAULT_BASE_URL).rstrip("/")
        self.timeout = timeout

    def chat(self, system: str, user: str) -> LLMResponse:
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "stream": False,
            "format": "json",
            "options": {"temperature": 0, "num_predict": 120},
        }
        start = time.perf_counter()
        try:
            resp = requests.post(self.base_url + "/api/chat", json=payload, timeout=self.timeout)
            resp.raise_for_status()
            data = resp.json()
            text = data.get("message", {}).get("content", "")
            return LLMResponse(text=text, latency_ms=(time.perf_counter() - start) * 1000)
        except Exception as exc:  # noqa: BLE001 - network/API failure must not stop the replay
            return LLMResponse(text="", latency_ms=(time.perf_counter() - start) * 1000, error=str(exc))
