#!/usr/bin/env python3
"""Validate groundedness strict/fallback policy without external API calls."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import rfp_scanner  # noqa: E402


class FakeResponse:
    def __init__(self, status_code: int, payload: dict | None = None, text: str = "") -> None:
        self.status_code = status_code
        self._payload = payload or {}
        self.text = text or ""

    def json(self) -> dict:
        return self._payload


def assert_true(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def run() -> None:
    risk = {
        "risk_factors": [
            {
                "category": "Qualification",
                "content": "Sample groundedness statement",
                "page_or_reference": "Section 1",
            }
        ]
    }

    # 1) strict(default): 404 must raise and must not call fallback.
    with mock.patch.dict(os.environ, {rfp_scanner.GROUNDEDNESS_CHAT_FALLBACK_ENV: "0"}, clear=False):
        with mock.patch("rfp_scanner.requests.post", return_value=FakeResponse(404, text="not found")):
            with mock.patch("rfp_scanner._check_groundedness_with_chat_fallback") as fallback_call:
                try:
                    rfp_scanner.check_groundedness("context", risk, "dummy-key")
                    raise AssertionError("Expected RuntimeError in strict mode on 404")
                except RuntimeError as exc:
                    assert_true(
                        rfp_scanner.GROUNDEDNESS_CHAT_FALLBACK_ENV in str(exc),
                        "Strict mode error should mention fallback env flag",
                    )
                fallback_call.assert_not_called()

    # 2) fallback enabled: 404 should call chat fallback.
    with mock.patch.dict(os.environ, {rfp_scanner.GROUNDEDNESS_CHAT_FALLBACK_ENV: "1"}, clear=False):
        with mock.patch("rfp_scanner.requests.post", return_value=FakeResponse(404, text="not found")):
            with mock.patch("rfp_scanner.LOGGER.warning"):
                with mock.patch("rfp_scanner._check_groundedness_with_chat_fallback", return_value=True) as fallback_call:
                    result = rfp_scanner.check_groundedness("context", risk, "dummy-key")
                    assert_true(result is True, "Fallback-enabled mode should return fallback result")
                    fallback_call.assert_called_once()

    # 3) dedicated endpoint success: parse response and return grounded label.
    with mock.patch.dict(os.environ, {rfp_scanner.GROUNDEDNESS_CHAT_FALLBACK_ENV: "0"}, clear=False):
        with mock.patch(
            "rfp_scanner.requests.post",
            return_value=FakeResponse(200, payload={"groundedness": "grounded"}, text="ok"),
        ):
            result = rfp_scanner.check_groundedness("context", risk, "dummy-key")
            assert_true(result is True, "Groundedness label 'grounded' should map to True")


if __name__ == "__main__":
    run()
    print("Groundedness policy validation passed.")
