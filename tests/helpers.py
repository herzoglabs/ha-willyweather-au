"""Test helpers."""

from __future__ import annotations

from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMockResponse


def json_response(payload, status: int = 200) -> AiohttpClientMockResponse:
    return AiohttpClientMockResponse("get", None, status=status, json=payload)
