"""Talking to a model provider just enough to check a key: list the account's models, and make
one short call to the chosen model. The runtime makes her real calls; this is only for setup
and `dealora doctor`. Standard library only.
"""

from __future__ import annotations

import json
import socket
import ssl
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from .providers import Provider

USER_AGENT = "dealora-setup"
PROMPT = "Reply with the single word OK."
ANTHROPIC_VERSION = "2023-06-01"


class LlmError(Exception):
    """kind: auth (key refused), model (no such model, or not on this account), quota (no balance
    or allowance left), rate (too many requests just now), connect, timeout, server, other."""

    def __init__(self, kind: str, detail: str, status: Optional[int] = None):
        super().__init__(f"{kind}: {detail}")
        self.kind, self.detail, self.status = kind, detail, status


def _headers(provider: Provider, key: str) -> Dict[str, str]:
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if provider.style == "anthropic":
        headers["anthropic-version"] = ANTHROPIC_VERSION
        if key:
            headers["x-api-key"] = key
    elif key:
        headers["Authorization"] = f"Bearer {key}"
    return headers


def _message(body: str) -> str:
    """The provider's own words for an error, from its JSON body when there is one."""
    try:
        data = json.loads(body)
    except ValueError:
        return " ".join(body.split())[:300]
    error = data.get("error") if isinstance(data, dict) else None
    if isinstance(error, dict):
        return str(error.get("message") or error.get("code") or error)[:300]
    if isinstance(error, str):
        return error[:300]
    if isinstance(data, dict):
        for key in ("message", "msg", "detail"):
            if data.get(key):
                return str(data[key])[:300]
    return " ".join(body.split())[:300]


def classify(status: int, body: str) -> LlmError:
    text = _message(body)
    lowered = text.lower()
    if status == 401:
        return LlmError("auth", text, status)
    if status == 402 or any(word in lowered for word in ("insufficient", "balance", "quota", "billing", "arrear",
                                                          "余额", "欠费", "credit")):
        return LlmError("quota", text, status)
    if status == 403:
        return LlmError("auth", text, status)
    if status == 429:
        return LlmError("rate", text, status)
    if status == 404 or (status == 400 and "model" in lowered):
        return LlmError("model", text, status)
    if status >= 500:
        return LlmError("server", text, status)
    return LlmError("other", f"HTTP {status}: {text}", status)


def _open(request: urllib.request.Request, timeout: float):
    try:
        return urllib.request.urlopen(request, timeout=timeout, context=ssl.create_default_context())
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace") if exc.fp else ""
        raise classify(exc.code, body) from None
    except (socket.timeout, TimeoutError):
        raise LlmError("timeout", f"no answer from {urlparse(request.full_url).hostname} within {timeout:g} s") from None
    except urllib.error.URLError as exc:
        reason = exc.reason
        if isinstance(reason, (socket.timeout, TimeoutError)):
            raise LlmError("timeout", f"no answer from {urlparse(request.full_url).hostname}") from None
        raise LlmError("connect", str(reason)[:200]) from None
    except (ssl.SSLError, OSError) as exc:
        raise LlmError("connect", str(exc)[:200]) from None


def _get_json(url: str, headers: Dict[str, str], timeout: float) -> Any:
    with _open(urllib.request.Request(url, headers=headers), timeout) as response:
        return json.loads(response.read().decode("utf-8", errors="replace"))


def list_models(provider: Provider, key: str, api: str = "", timeout: float = 15.0) -> Optional[List[str]]:
    """The model names the account can use, or None when this provider does not list them.
    Raises LlmError for a refused key or an unreachable API."""
    base = (api or provider.api).rstrip("/")
    url = f"{base}/v1/models" if provider.style == "anthropic" else f"{base}/models"
    try:
        data = _get_json(url, _headers(provider, key), timeout)
    except LlmError as exc:
        if exc.kind in ("model", "other", "server"):        # no list here: not a problem with the key
            return None
        raise
    except ValueError:
        return None
    items = data.get("data") if isinstance(data, dict) else data
    if not isinstance(items, list):
        items = (data or {}).get("models") if isinstance(data, dict) else None
    names = []
    for item in items or []:
        name = item.get("id") or item.get("name") if isinstance(item, dict) else item
        if isinstance(name, str) and name:
            names.append(name[len("models/"):] if name.startswith("models/") else name)
    return names or None


def try_model(provider: Provider, key: str, model: str, api: str = "", timeout: float = 60.0) -> str:
    """One short call to *model*. Returns the first words of its answer (may be empty for a model
    that thinks first); raises LlmError when the call is refused."""
    base = (api or provider.api).rstrip("/")
    headers = {**_headers(provider, key), "Content-Type": "application/json"}
    if provider.style == "anthropic":
        body = {"model": model, "max_tokens": 16, "messages": [{"role": "user", "content": PROMPT}]}
        request = urllib.request.Request(f"{base}/v1/messages", data=json.dumps(body).encode(), headers=headers)
        with _open(request, timeout) as response:
            data = json.loads(response.read().decode("utf-8", errors="replace"))
        parts = data.get("content") if isinstance(data, dict) else None
        return "".join(part.get("text", "") for part in parts or [] if isinstance(part, dict)).strip()[:80]
    # Streamed, and closed at the first words: some services refuse a plain call to a model that
    # thinks first, and a thinking model would otherwise run on before answering.
    body = {"model": model, "stream": True, "messages": [{"role": "user", "content": PROMPT}]}
    request = urllib.request.Request(f"{base}/chat/completions", data=json.dumps(body).encode(),
                                     headers={**headers, "Accept": "text/event-stream"})
    with _open(request, timeout) as response:
        for raw in response:
            line = raw.decode("utf-8", errors="replace").strip()
            if not line.startswith("data:"):
                if line.startswith("{"):                       # a service that answered without streaming
                    return _first_words(json.loads(line))
                continue
            payload = line[len("data:"):].strip()
            if payload == "[DONE]":
                break
            try:
                chunk = json.loads(payload)
            except ValueError:
                continue
            if isinstance(chunk, dict) and chunk.get("error"):
                raise classify(400, json.dumps(chunk))
            words = _first_words(chunk)
            if words is not None:
                return words
    return ""


def _first_words(chunk: Any) -> Optional[str]:
    """The text a chunk carries (or "" for one that only shows the model thinking); None for none."""
    choices = chunk.get("choices") if isinstance(chunk, dict) else None
    if not choices:
        return None
    choice = choices[0] or {}
    part = choice.get("delta") or choice.get("message") or {}
    text = part.get("content")
    if text:
        return str(text).strip()[:80]
    if part.get("reasoning_content") or part.get("reasoning"):
        return ""
    return None
