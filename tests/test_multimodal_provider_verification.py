"""Tests for the real multimodal provider semantic verification path.

The live test is SKIP when provider credentials are unavailable. The skip
message names the required environment variables. Other tests use injected
credentials and a fake transport so credential gating, payloads, and result
classification are verified without network access.
"""
from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

from engine.multimodal_verification import (
    ENV_API_KEY,
    ENV_MODEL,
    ENV_PROVIDER,
    ProviderRequestError,
    _make_test_png,
    _make_test_wav,
    verify_multimodal_provider,
)

ROOT = Path(__file__).resolve().parents[1]
PREFIX = "CSNEXT_MULTIMODAL_VERIFY_"


def _clean_env(**values: str) -> dict[str, str]:
    env = {key: value for key, value in os.environ.items() if not key.startswith(PREFIX)}
    env.update(values)
    return env


def _reply(text: str) -> dict:
    return {"choices": [{"message": {"role": "assistant", "content": text}}]}


class MultimodalProviderVerificationTest(unittest.TestCase):
    def test_generated_media_have_expected_magic_and_known_signal(self):
        png = _make_test_png()
        wav = _make_test_wav()
        self.assertTrue(png.startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertTrue(wav.startswith(b"RIFF"))
        self.assertGreater(len(wav), 30000)

    def test_missing_credentials_returns_clear_skip(self):
        result = verify_multimodal_provider(env=_clean_env())
        self.assertEqual(result["state"], "SKIP")
        self.assertIn("SKIP", result["reason"])
        self.assertIn(ENV_PROVIDER, result["reason"])
        self.assertEqual(result["checks"]["image"]["status"], "SKIP")
        self.assertEqual(result["checks"]["audio"]["status"], "SKIP")

    def test_paid_model_requires_explicit_approval_skip(self):
        env = _clean_env(**{
            ENV_PROVIDER: "openrouter",
            ENV_MODEL: "vendor/non-free-model",
            ENV_API_KEY: "not-a-real-key",
        })
        result = verify_multimodal_provider(env=env, post=lambda *args: self.fail("transport must not be called"))
        self.assertEqual(result["state"], "SKIP")
        self.assertIn("ALLOW_PAID", result["reason"])

    def test_image_and_audio_pass_with_injected_provider_transport(self):
        calls = []

        def fake_post(url, api_key, payload, timeout):
            calls.append(payload)
            if payload["messages"][0]["content"][1]["type"] == "image_url":
                return _reply("The image shows a red square in the center.")
            return _reply("It is not silent; it contains a continuous tone.")

        env = _clean_env(**{
            ENV_PROVIDER: "openrouter",
            ENV_MODEL: "test/model:free",
            ENV_API_KEY: "secret-key-that-must-not-leak",
        })
        result = verify_multimodal_provider(env=env, post=fake_post)
        self.assertEqual(result["state"], "PASS", result)
        self.assertEqual(result["checks"]["image"]["status"], "PASS")
        self.assertEqual(result["checks"]["audio"]["status"], "PASS")
        self.assertEqual(len(calls), 2)
        image_part = calls[0]["messages"][0]["content"][1]
        self.assertTrue(image_part["image_url"]["url"].startswith("data:image/png;base64,"))
        self.assertTrue(base64.b64decode(image_part["image_url"]["url"].split(",", 1)[1]).startswith(b"\x89PNG"))
        audio_part = calls[1]["messages"][0]["content"][1]
        self.assertEqual(audio_part["type"], "input_audio")
        self.assertEqual(audio_part["input_audio"]["format"], "wav")
        self.assertTrue(base64.b64decode(audio_part["input_audio"]["data"]).startswith(b"RIFF"))
        self.assertNotIn("secret-key-that-must-not-leak", json.dumps(result))

    def test_wrong_image_answer_fails_without_calling_audio(self):
        calls = []

        def fake_post(url, api_key, payload, timeout):
            calls.append(payload)
            return _reply("A blue circle.")

        env = _clean_env(**{
            ENV_PROVIDER: "kilo",
            ENV_MODEL: "kilo-auto/free",
        })
        result = verify_multimodal_provider(env=env, post=fake_post)
        self.assertEqual(result["state"], "FAIL")
        self.assertEqual(result["checks"]["image"]["status"], "FAIL")
        self.assertEqual(result["checks"]["audio"]["status"], "SKIP")
        self.assertEqual(len(calls), 1)

    def test_provider_audio_rejection_marks_partial_not_verified(self):
        def fake_post(url, api_key, payload, timeout):
            if payload["messages"][0]["content"][1]["type"] == "image_url":
                return _reply("red square")
            raise ProviderRequestError(400, "audio input is not supported by this model")

        env = _clean_env(**{
            ENV_PROVIDER: "groq",
            ENV_MODEL: "test-model",
            ENV_API_KEY: "test-key",
            PREFIX + "ALLOW_PAID": "1",
        })
        result = verify_multimodal_provider(env=env, post=fake_post)
        self.assertEqual(result["state"], "PARTIAL")
        self.assertEqual(result["checks"]["image"]["status"], "PASS")
        self.assertEqual(result["checks"]["audio"]["status"], "NOT_VERIFIED")
        self.assertIn("audio", result["reason"])

    def test_audio_can_be_disabled_explicitly_as_skip(self):
        env = _clean_env(**{
            ENV_PROVIDER: "openrouter",
            ENV_MODEL: "test/model:free",
            ENV_API_KEY: "test-key",
            PREFIX + "AUDIO": "0",
        })
        result = verify_multimodal_provider(
            env=env, post=lambda *args: _reply("There is a red square."),
        )
        self.assertEqual(result["state"], "PARTIAL")
        self.assertEqual(result["checks"]["image"]["status"], "PASS")
        self.assertEqual(result["checks"]["audio"]["status"], "SKIP")
        self.assertIn("AUDIO=0", result["checks"]["audio"]["reason"])

    def test_cli_prints_skip_and_exit_77_without_credentials(self):
        env = _clean_env(PYTHONPATH=str(ROOT))
        completed = subprocess.run(
            [sys.executable, "-m", "engine.multimodal_verification"],
            cwd=ROOT, env=env, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(completed.returncode, 77, completed.stderr)
        payload = json.loads(completed.stdout)
        self.assertEqual(payload["state"], "SKIP")
        self.assertTrue(payload["reason"].startswith("SKIP:"))
        self.assertIn(ENV_PROVIDER, payload["reason"])

    def test_live_provider_semantic_inspection_when_credentials_exist(self):
        env = {key: value for key, value in os.environ.items() if key.startswith(PREFIX)}
        configured = verify_multimodal_provider(env=env)
        if configured["state"] == "SKIP":
            self.skipTest(
                configured["reason"]
                + " (required env: CSNEXT_MULTIMODAL_VERIFY_PROVIDER, CSNEXT_MULTIMODAL_VERIFY_MODEL, "
                + "CSNEXT_MULTIMODAL_VERIFY_API_KEY; optional ALLOW_PAID/AUDIO/BASE_URL)"
            )
        result = verify_multimodal_provider()
        self.assertEqual(result["state"], "PASS", result)


if __name__ == "__main__":
    unittest.main()
