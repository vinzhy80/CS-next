"""Provider-backed assistant inference for Conversation-first CS-next.

This adapter deliberately uses Python's standard library so it can run in the
embedded Debian ARM64 runtime without installing a local model or requiring a
provider SDK. Credentials are request-scoped: they are never persisted,
returned, included in prompts, or written to logs.
"""
from __future__ import annotations

import json
import re
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from engine.conversations import append_message, get_conversation
from engine.workspaces import WorkspaceError

PROVIDERS = {
    "groq": "https://api.groq.com/openai/v1/chat/completions",
    "openrouter": "https://openrouter.ai/api/v1/chat/completions",
    "google": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
    "z.ai": "https://api.z.ai/api/paas/v4/chat/completions",
}
_MAX_PROMPT_CHARS = 48_000
_MAX_REPLY_CHARS = 60_000
_MAX_RESPONSE_BYTES = 1_000_000
_TIMEOUT_SECONDS = 45
_MODEL_RE = re.compile(r"^[A-Za-z0-9._:/@+-]{1,200}$")


def _required_text(value: Any, field: str, limit: int) -> str:
    if not isinstance(value, str):
        raise WorkspaceError(f"{field} harus berupa teks")
    clean = value.strip()
    if not clean or len(clean) > limit or any(ord(ch) < 32 and ch not in "\n\t" for ch in clean):
        raise WorkspaceError(f"{field} kosong atau tidak valid")
    return clean


def _messages(conversation: dict[str, Any]) -> list[dict[str, str]]:
    messages = []
    total = 0
    for item in conversation.get("messages", [])[-40:]:
        role = item.get("role")
        content = item.get("content", "")
        if role not in {"user", "assistant"} or not isinstance(content, str) or not content.strip():
            continue
        total += len(content)
        if total > _MAX_PROMPT_CHARS:
            raise WorkspaceError("Riwayat percakapan terlalu panjang untuk satu permintaan")
        messages.append({"role": role, "content": content})
    if not messages or messages[-1]["role"] != "user":
        raise WorkspaceError("Percakapan harus berakhir dengan pesan pengguna")
    return messages


def _request_completion(endpoint: str, api_key: str, model: str, messages: list[dict[str, str]]) -> str:
    payload = json.dumps({
        "model": model,
        "messages": messages,
        "temperature": 0.7,
        "stream": False,
    }, ensure_ascii=False, allow_nan=False).encode("utf-8")
    request = Request(
        endpoint,
        data=payload,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "CS-next/0.1",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=_TIMEOUT_SECONDS) as response:
            raw = response.read(_MAX_RESPONSE_BYTES + 1)
            if len(raw) > _MAX_RESPONSE_BYTES:
                raise WorkspaceError("Respons provider melebihi batas 1 MB")
    except HTTPError as exc:
        # Never forward provider response bodies: they may contain request
        # echoes or other sensitive diagnostic data.
        raise WorkspaceError(f"Provider menolak permintaan (HTTP {exc.code})") from None
    except (URLError, TimeoutError, OSError) as exc:
        raise WorkspaceError("Provider tidak dapat dijangkau atau waktu permintaan habis") from None

    try:
        data = json.loads(raw.decode("utf-8"))
        answer = data["choices"][0]["message"]["content"]
    except (UnicodeError, json.JSONDecodeError, KeyError, IndexError, TypeError) as exc:
        raise WorkspaceError("Provider mengembalikan format respons yang tidak didukung") from None
    if not isinstance(answer, str) or not answer.strip():
        raise WorkspaceError("Provider tidak mengembalikan jawaban teks")
    answer = answer.strip()
    if len(answer) > _MAX_REPLY_CHARS:
        answer = answer[:_MAX_REPLY_CHARS].rstrip()
    return answer


def respond_to_conversation(
    conversation_id: str,
    message: str,
    *,
    provider: str,
    model: str,
    api_key: str,
) -> dict[str, Any]:
    """Persist a user turn, request one real provider completion, then persist it.

    On provider failure the user message remains saved and no assistant success
    message is fabricated. The caller must supply credentials for this request;
    this module does not store them.
    """
    if not isinstance(provider, str) or provider not in PROVIDERS:
        raise WorkspaceError("Provider belum didukung oleh adapter percakapan")
    clean_model = _required_text(model, "Model", 200)
    if not _MODEL_RE.fullmatch(clean_model):
        raise WorkspaceError("ID model tidak valid")
    clean_key = _required_text(api_key, "API key", 4096)
    if any(ch.isspace() for ch in clean_key):
        raise WorkspaceError("API key tidak boleh mengandung spasi")
    clean_message = _required_text(message, "Pesan", _MAX_REPLY_CHARS)

    conversation = get_conversation(conversation_id)
    if conversation.get("status") != "active":
        raise WorkspaceError("Percakapan yang diarsipkan tidak dapat menerima pesan")
    append_message(conversation_id, {"role": "user", "content": clean_message})
    updated = get_conversation(conversation_id)
    answer = _request_completion(PROVIDERS[provider], clean_key, clean_model, _messages(updated))
    assistant_message = append_message(
        conversation_id,
        {"role": "assistant", "content": answer, "metadata": {"provider": provider, "model": clean_model}},
    )
    return {
        "conversation_id": conversation_id,
        "assistant_message": assistant_message,
        "provider": provider,
        "model": clean_model,
    }
