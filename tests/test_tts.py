"""Voice-provider routing tests. No network calls."""

from __future__ import annotations

import asyncio
import os
import unittest
from unittest.mock import patch

from backend import tts


def _edge_result(*_args, **_kwargs):
    return {"audio": b"edge-audio", "media_type": "audio/mpeg", "voice": "Edge - test"}


def _deepgram_result(*_args, **_kwargs):
    return {
        "audio": b"deepgram-audio",
        "media_type": "audio/mpeg",
        "voice": "Deepgram - test",
    }


class ProviderLockTests(unittest.TestCase):
    def _run(self, text, preferred, deepgram, edge):
        env = {"DEEPGRAM_API_KEY": "test-key", "TTS_PROVIDER": "auto"}
        with patch.dict(os.environ, env, clear=False), patch.object(
            tts, "_deepgram", side_effect=deepgram
        ) as deepgram_mock, patch.object(tts, "_edge", side_effect=edge) as edge_mock, patch.object(
            tts._LOGGER, "warning"
        ):
            result = asyncio.run(
                tts.synthesize(text, "en-IN", "male", preferred=preferred)
            )
        return result, deepgram_mock, edge_mock

    def test_english_first_reply_locks_deepgram(self):
        result, deepgram_mock, edge_mock = self._run(
            "Hello there.", None, _deepgram_result, _edge_result
        )
        self.assertIsNotNone(result)
        self.assertEqual(result[2], "deepgram")
        self.assertEqual(deepgram_mock.call_count, 1)
        self.assertEqual(edge_mock.call_count, 0)

    def test_a_locked_deepgram_does_not_slide_to_edge(self):
        result, deepgram_mock, edge_mock = self._run(
            "Hello there.",
            "deepgram",
            RuntimeError("slow provider"),
            _edge_result,
        )
        self.assertIsNone(result)
        self.assertEqual(deepgram_mock.call_count, 2)
        self.assertEqual(edge_mock.call_count, 0)

    def test_a_locked_edge_stays_on_edge(self):
        result, deepgram_mock, edge_mock = self._run(
            "Hello there.", "edge", _deepgram_result, _edge_result
        )
        self.assertIsNotNone(result)
        self.assertEqual(result[2], "edge")
        self.assertEqual(deepgram_mock.call_count, 0)
        self.assertEqual(edge_mock.call_count, 1)

    def test_hindi_never_uses_deepgram_even_with_a_stale_lock(self):
        result, deepgram_mock, edge_mock = self._run(
            "\u0928\u092e\u0938\u094d\u0924\u0947\u0964", "deepgram", _deepgram_result, _edge_result
        )
        self.assertIsNotNone(result)
        self.assertEqual(result[2], "edge")
        self.assertEqual(deepgram_mock.call_count, 0)
        self.assertEqual(edge_mock.call_count, 1)


if __name__ == "__main__":
    unittest.main()
