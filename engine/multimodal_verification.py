"""Real provider verification for multimodal semantic inspection.

This module is a verification harness, not a product feature. It sends a
generated test image (red square on white) and a generated test audio signal
(440 Hz tone) to an OpenAI-compatible provider endpoint and checks that the
model's answer describes what is actually in each payload.

Without credentials the harness reports ``state="SKIP"`` with an explicit
reason. It never invents a pass. Provider API keys are read only from the
environment or the caller's mapping and are never returned in results.

Environment variables:
  CSNEXT_MULTIMODAL_VERIFY_PROVIDER   openrouter|groq|google|z.ai|kilo|custom
  CSNEXT_MULTIMODAL_VERIFY_MODEL      exact available model ID
  CSNEXT_MULTIMODAL_VERIFY_API_KEY    required except kilo (anonymous allowed)
  CSNEXT_MULTIMODAL_VERIFY_BASE_URL   required for custom; optional override
  CSNEXT_MULTIMODAL_VERIFY_ALLOW_PAID set to 1 for models not marked free
  CSNEXT_MULTIMODAL_VERIFY_AUDIO      set to 0 to skip the audio check
  CSNEXT_MULTIMODAL_VERIFY_TIMEOUT    request timeout seconds (default 90)

CLI exit codes: 0 PASS, 77 SKIP (no credentials/config or paid not approved),
2 PARTIAL (image verified, audio not verified), 1 FAIL.
"""
from __future__ import annotations

import base64
import json
import os
import struct
import sys
import urllib.error
import urllib.request
import wave
import zlib
from datetime import datetime, timezone
from typing import Any, Callable, Mapping
from urllib.parse import urlparse

ENV_PROVIDER = "CSNEXT_MULTIMODAL_VERIFY_PROVIDER"
ENV_MODEL = "CSNEXT_MULTIMODAL_VERIFY_MODEL"
ENV_API_KEY = "CSNEXT_MULTIMODAL_VERIFY_API_KEY"
ENV_BASE_URL = "CSNEXT_MULTIMODAL_VERIFY_BASE_URL"
ENV_ALLOW_PAID = "CSNEXT_MULTIMODAL_VERIFY_ALLOW_PAID"
ENV_AUDIO = "CSNEXT_MULTIMODAL_VERIFY_AUDIO"
ENV_TIMEOUT = "CSNEXT_MULTIMODAL_VERIFY_TIMEOUT"

PROVIDER_ENDPOINTS = {
    "openrouter": "https://openrouter.ai/api/v1/chat/completions",
    "groq": "https://api.groq.com/openai/v1/chat/completions",
    "google": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
    "z.ai": "https://api.z.ai/api/paas/v4/chat/completions",
    "kilo": "https://ai-gateway.kilo.ai/api/v1/chat/completions",
}

IMAGE_PROMPT = (
    "Look at this test image. State the color and shape of the object in the "
    "center. Answer in one short sentence."
)
AUDIO_PROMPT = (
    "Listen to this test audio. Is it silent, or does it contain a continuous "
    "tone? Answer in one short sentence."
)
_IMAGE_COLOR_TOKENS = ("red", "merah")
_IMAGE_SHAPE_TOKENS = ("square", "kotak", "persegi", "segi empat", "segiempat", "rectangle", "block")
_AUDIO_POSITIVE_TOKENS = (
    "tone", "beep", "bunyi", "nada", "sine", "pitch", "frequency", "frekuensi",
    "continuous", "terus-menerus", "oscillat", "440", "sinus",
)


class ProviderRequestError(Exception):
    """Sanitized provider request failure. Never contains credentials."""

    def __init__(self, status: int, message: str):
        self.status = status
        self.message = message
        super().__init__(f"HTTP {status}: {message}")


def _make_test_png() -> bytes:
    """Return a 64x64 RGB PNG: white background with a red square in the center."""
    width = height = 64
    rows = bytearray()
    for y in range(height):
        rows.append(0)  # PNG filter type None
        for x in range(width):
            if 16 <= x < 48 and 16 <= y < 48:
                rows += bytes((220, 20, 20))
            else:
                rows += bytes((255, 255, 255))

    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(bytes(rows), 9))
        + chunk(b"IEND", b"")
    )


def _make_test_wav() -> bytes:
    """Return a 1-second 16 kHz mono WAV containing a 440 Hz sine tone."""
    import io
    import math

    rate = 16000
    frames = bytearray()
    for index in range(rate):
        sample = int(12000 * math.sin(2 * math.pi * 440 * index / rate))
        frames += struct.pack("<h", sample)
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as stream:
        stream.setnchannels(1)
        stream.setsampwidth(2)
        stream.setframerate(rate)
        stream.writeframes(bytes(frames))
    return buffer.getvalue()


def _clean(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    return " ".join(value.strip().split())[:2000]


def _free_model(provider: str, model: str) -> bool:
    if provider in ("openrouter", "kilo"):
        return model.endswith(":free") or model.endswith("/free")
    if provider == "z.ai":
        return model.lower().endswith("-flash")
    return False


def _normalize_endpoint(value: str) -> str:
    value = value.strip().rstrip("/")
    if not value:
        return ""
    if value.endswith("/chat/completions"):
        return value
    return value + "/chat/completions"


def _configuration(env: Mapping[str, str]) -> dict[str, Any]:
    """Validate configuration. Returns either a ready config or a SKIP reason."""
    provider = _clean(env.get(ENV_PROVIDER)).lower()
    model = _clean(env.get(ENV_MODEL))
    api_key = env.get(ENV_API_KEY, "").strip()
    missing = [name for name, value in ((ENV_PROVIDER, provider), (ENV_MODEL, model)) if not value]
    if provider and provider not in (*PROVIDER_ENDPOINTS, "custom"):
        return {"skip": f"unsupported {ENV_PROVIDER}={provider!r}; use openrouter, groq, google, z.ai, kilo, or custom"}
    if provider != "kilo" and not api_key:
        missing.append(ENV_API_KEY)
    if provider == "custom" and not env.get(ENV_BASE_URL, "").strip():
        missing.append(ENV_BASE_URL)
    if missing:
        return {"skip": "multimodal provider credentials are not available; set " + ", ".join(missing)}
    if provider == "custom":
        endpoint = _normalize_endpoint(env.get(ENV_BASE_URL, ""))
    else:
        endpoint = _normalize_endpoint(env.get(ENV_BASE_URL, "")) or PROVIDER_ENDPOINTS[provider]
    parsed = urlparse(endpoint)
    if parsed.scheme == "https":
        pass
    elif parsed.scheme == "http" and parsed.hostname in ("127.0.0.1", "localhost", "::1"):
        pass
    else:
        return {"skip": f"{ENV_BASE_URL} must be an https URL (or loopback http for a local provider gateway)"}
    if not _free_model(provider, model) and env.get(ENV_ALLOW_PAID, "") != "1":
        return {
            "skip": (
                f"model {model!r} for provider {provider!r} is not confirmed free; "
                f"set {ENV_ALLOW_PAID}=1 only after confirming the account/model terms"
            )
        }
    try:
        timeout = float(env.get(ENV_TIMEOUT, "90"))
    except ValueError:
        timeout = 90.0
    timeout = max(5.0, min(300.0, timeout))
    return {
        "provider": provider,
        "model": model,
        "api_key": api_key or ("anonymous" if provider == "kilo" else ""),
        "endpoint": endpoint,
        "timeout": timeout,
        "audio_enabled": env.get(ENV_AUDIO, "1") != "0",
    }


def _default_post(url: str, api_key: str, payload: dict[str, Any], timeout: float) -> dict[str, Any]:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
            "User-Agent": "CS-next-multimodal-verification/1",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read(2_000_000)
    except urllib.error.HTTPError as exc:
        raw = exc.read(8192) if exc.fp else b""
        message = ""
        try:
            body = json.loads(raw.decode("utf-8", "replace"))
            error = body.get("error", body) if isinstance(body, dict) else body
            if isinstance(error, dict):
                message = str(error.get("message") or error.get("code") or "")
            else:
                message = str(error)
        except (ValueError, UnicodeError):
            message = raw.decode("utf-8", "replace")
        message = _clean(message)
        if api_key:
            message = message.replace(api_key, "[redacted]")
        raise ProviderRequestError(exc.code, message[:400] or "provider request failed") from None
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        reason = str(getattr(exc, "reason", exc))
        if api_key:
            reason = reason.replace(api_key, "[redacted]")
        raise ProviderRequestError(0, "transport error: " + _clean(reason)[:300]) from None
    try:
        data = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeError):
        raise ProviderRequestError(0, "provider returned non-JSON response") from None
    if not isinstance(data, dict):
        raise ProviderRequestError(0, "provider returned an unexpected response shape")
    return data


def _extract_text(response: dict[str, Any]) -> str:
    choices = response.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        return ""
    message = choices[0].get("message")
    if not isinstance(message, dict):
        return ""
    content = message.get("content")
    if isinstance(content, str):
        return _clean(content)
    if isinstance(content, list):
        parts = []
        for part in content:
            if isinstance(part, dict) and isinstance(part.get("text"), str):
                parts.append(part["text"])
            elif isinstance(part, str):
                parts.append(part)
        return _clean(" ".join(parts))
    return ""


def _load_audio_base64() -> str:
    return base64.b64encode(_make_test_wav()).decode("ascii")


def _check_image(answer: str) -> dict[str, Any]:
    lowered = answer.lower()
    has_color = any(token in lowered for token in _IMAGE_COLOR_TOKENS)
    has_shape = any(token in lowered for token in _IMAGE_SHAPE_TOKENS)
    if has_color and has_shape:
        return {"status": "PASS", "observed_excerpt": answer[:300]}
    return {
        "status": "FAIL",
        "observed_excerpt": answer[:300],
        "reason": "answer did not identify both the red color and the square shape",
    }


def _check_audio(answer: str) -> dict[str, Any]:
    lowered = answer.lower()
    if any(token in lowered for token in _AUDIO_POSITIVE_TOKENS):
        return {"status": "PASS", "observed_excerpt": answer[:300]}
    return {
        "status": "FAIL",
        "observed_excerpt": answer[:300],
        "reason": "answer did not identify a continuous tone",
    }


def _audio_rejected(error: ProviderRequestError) -> bool:
    if error.status in (400, 404, 415, 422):
        return True
    lowered = error.message.lower()
    return any(token in lowered for token in ("audio", "multimodal", "content type", "unsupported", "not support"))


def verify_multimodal_provider(
    *,
    env: Mapping[str, str] | None = None,
    post: Callable[[str, str, dict[str, Any], float], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Run image and audio semantic checks against a configured provider.

    ``env`` and ``post`` are injectable for tests. The default uses process
    environment variables and a real HTTPS POST to the provider endpoint.
    """
    source_env = os.environ if env is None else env
    transport = post or _default_post
    config = _configuration(source_env)
    base_result: dict[str, Any] = {
        "verification_path": "engine.multimodal_verification",
        "checked_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "provider": _clean(source_env.get(ENV_PROVIDER)).lower() or None,
        "model": _clean(source_env.get(ENV_MODEL)) or None,
        "endpoint": None,
    }
    if "skip" in config:
        reason = "SKIP: " + config["skip"]
        return {
            **base_result,
            "state": "SKIP",
            "reason": reason,
            "checks": {
                "image": {"status": "SKIP", "reason": reason},
                "audio": {"status": "SKIP", "reason": reason},
            },
        }
    base_result.update({"provider": config["provider"], "model": config["model"], "endpoint": config["endpoint"]})
    image_bytes = _make_test_png()
    image_payload = {
        "model": config["model"],
        "messages": [{
            "role": "user",
            "content": [
                {"type": "text", "text": IMAGE_PROMPT},
                {"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(image_bytes).decode("ascii")}},
            ],
        }],
        "max_tokens": 120,
        "temperature": 0,
    }
    checks: dict[str, Any] = {}
    try:
        response = transport(config["endpoint"], config["api_key"], image_payload, config["timeout"])
    except ProviderRequestError as exc:
        message = exc.message.replace(config["api_key"], "[redacted]") if config["api_key"] else exc.message
        checks["image"] = {"status": "FAIL", "reason": f"provider request failed: HTTP {exc.status}: {message}"[:400]}
        checks["audio"] = {"status": "SKIP", "reason": "image verification failed first"}
        return {**base_result, "state": "FAIL", "reason": "image provider request failed", "checks": checks}
    answer = _extract_text(response)
    if not answer:
        checks["image"] = {"status": "FAIL", "reason": "provider response had no text content"}
    else:
        checks["image"] = _check_image(answer)
    if checks["image"]["status"] != "PASS":
        checks["audio"] = {"status": "SKIP", "reason": "image verification failed first"}
        return {
            **base_result,
            "state": "FAIL",
            "reason": checks["image"].get("reason") or "image semantic check failed",
            "checks": checks,
        }

    if not config["audio_enabled"]:
        checks["audio"] = {"status": "SKIP", "reason": f"{ENV_AUDIO}=0 (audio check disabled by caller)"}
        return {
            **base_result,
            "state": "PARTIAL",
            "reason": "image semantic check passed; audio semantic check skipped by configuration",
            "checks": checks,
        }
    audio_payload = {
        "model": config["model"],
        "messages": [{
            "role": "user",
            "content": [
                {"type": "text", "text": AUDIO_PROMPT},
                {"type": "input_audio", "input_audio": {"data": _load_audio_base64(), "format": "wav"}},
            ],
        }],
        "max_tokens": 120,
        "temperature": 0,
    }
    try:
        response = transport(config["endpoint"], config["api_key"], audio_payload, config["timeout"])
    except ProviderRequestError as exc:
        message = exc.message.replace(config["api_key"], "[redacted]") if config["api_key"] else exc.message
        if _audio_rejected(exc):
            checks["audio"] = {
                "status": "NOT_VERIFIED",
                "reason": f"provider rejected audio input: HTTP {exc.status}: {message}"[:400],
            }
            return {
                **base_result,
                "state": "PARTIAL",
                "reason": "image semantic check passed; provider does not accept this audio input",
                "checks": checks,
            }
        checks["audio"] = {"status": "FAIL", "reason": f"provider request failed: HTTP {exc.status}: {message}"[:400]}
        return {**base_result, "state": "FAIL", "reason": "audio provider request failed", "checks": checks}
    answer = _extract_text(response)
    if not answer:
        checks["audio"] = {"status": "FAIL", "reason": "provider response had no text content"}
    else:
        checks["audio"] = _check_audio(answer)
    if checks["audio"]["status"] != "PASS":
        return {
            **base_result,
            "state": "FAIL",
            "reason": checks["audio"].get("reason") or "audio semantic check failed",
            "checks": checks,
        }
    return {
        **base_result,
        "state": "PASS",
        "reason": "image and audio semantic checks passed with the provider",
        "checks": checks,
    }


def main() -> int:
    result = verify_multimodal_provider()
    state = result.get("state")
    if state == "SKIP" and not str(result.get("reason", "")).startswith("SKIP: "):
        result["reason"] = "SKIP: " + str(result.get("reason", ""))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if state == "PASS":
        return 0
    if state == "SKIP":
        return 77
    if state == "PARTIAL":
        return 2
    return 1


if __name__ == "__main__":
    sys.exit(main())
