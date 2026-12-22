"""Model providers: where answers and judgements come from.

Every provider turns a list of chat messages into a :class:`Completion`.
``OllamaProvider`` talks to a local Ollama server, so runs cost nothing.
``CachedProvider`` wraps any provider and stores responses on disk, which
makes reruns fast and makes a run reproducible from its cache file.
"""

from __future__ import annotations

import hashlib
import json
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

import httpx

Message = dict[str, str]


@dataclass
class Completion:
    text: str
    latency_ms: float = 0.0
    output_tokens: int = 0
    cached: bool = False


class Provider(Protocol):
    @property
    def name(self) -> str: ...

    def complete(self, messages: list[Message], *, temperature: float = 0.0) -> Completion: ...


@dataclass
class OllamaProvider:
    """Chat completions from a local Ollama server (``ollama serve``)."""

    model: str
    host: str = "http://localhost:11434"
    seed: int = 7
    timeout: float = 120.0
    client: httpx.Client | None = None

    @property
    def name(self) -> str:
        return f"ollama:{self.model}"

    def complete(self, messages: list[Message], *, temperature: float = 0.0) -> Completion:
        client = self.client or httpx.Client(timeout=self.timeout)
        body = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": temperature, "seed": self.seed},
        }
        start = time.perf_counter()
        try:
            resp = client.post(f"{self.host}/api/chat", json=body)
        except httpx.ConnectError as exc:
            raise RuntimeError(
                f"Could not reach Ollama at {self.host}. Start it with `ollama serve` "
                f"and pull the model with `ollama pull {self.model}`."
            ) from exc
        if resp.status_code == 404:
            raise RuntimeError(f"Ollama has no model {self.model!r}. Run `ollama pull {self.model}`.")
        resp.raise_for_status()
        data = resp.json()
        return Completion(
            text=data.get("message", {}).get("content", ""),
            latency_ms=(time.perf_counter() - start) * 1000,
            output_tokens=int(data.get("eval_count", 0) or 0),
        )


@dataclass
class FunctionProvider:
    """A provider backed by a Python function: used in tests and for offline demos."""

    fn: Callable[[list[Message]], str]
    name: str = "function"

    def complete(self, messages: list[Message], *, temperature: float = 0.0) -> Completion:
        return Completion(text=self.fn(messages))


@dataclass
class CachedProvider:
    """Wraps a provider and stores every response in a JSON file keyed by request hash."""

    inner: Provider
    path: Path
    _store: dict[str, dict] = field(default_factory=dict, init=False, repr=False)

    def __post_init__(self) -> None:
        self.path = Path(self.path)
        if self.path.exists():
            self._store = json.loads(self.path.read_text(encoding="utf-8"))

    @property
    def name(self) -> str:
        return self.inner.name

    def _key(self, messages: list[Message], temperature: float) -> str:
        blob = json.dumps([self.inner.name, temperature, messages], sort_keys=True)
        return hashlib.sha256(blob.encode()).hexdigest()

    def complete(self, messages: list[Message], *, temperature: float = 0.0) -> Completion:
        key = self._key(messages, temperature)
        if key in self._store:
            hit = self._store[key]
            return Completion(hit["text"], hit.get("latency_ms", 0.0), hit.get("output_tokens", 0), cached=True)
        result = self.inner.complete(messages, temperature=temperature)
        self._store[key] = {
            "text": result.text,
            "latency_ms": result.latency_ms,
            "output_tokens": result.output_tokens,
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self._store, indent=1), encoding="utf-8")
        return result


def make_provider(spec: str, *, host: str = "http://localhost:11434") -> Provider:
    """Build a provider from a spec such as ``ollama:llama3.2:3b``."""
    kind, _, model = spec.partition(":")
    if kind == "ollama" and model:
        return OllamaProvider(model=model, host=host)
    raise ValueError(f"unsupported provider spec {spec!r}; use 'ollama:<model>'")
