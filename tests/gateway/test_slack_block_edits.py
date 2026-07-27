"""Slack progress edit Block Kit fallback tests.

The workspace rejects ``chat.update(text=...)`` at around 4,001 chars, so long
editable progress messages need a short fallback text plus section blocks.
"""

from unittest.mock import AsyncMock, MagicMock

import pytest

from gateway.config import PlatformConfig
from plugins.platforms.slack.adapter import SlackAdapter, _apply_yaml_config


def _make_adapter(extra=None):
    config = PlatformConfig(enabled=True, token="xoxb-fake", extra=extra or {})
    adapter = SlackAdapter(config)
    adapter._app = MagicMock()
    client = MagicMock()
    client.chat_update = AsyncMock(return_value={"ok": True})
    adapter._get_client = MagicMock(return_value=client)
    return adapter, client


@pytest.mark.asyncio
async def test_long_edit_uses_blocks_when_enabled():
    adapter, client = _make_adapter({"render_long_edits_as_blocks": True})

    result = await adapter.edit_message("C123", "123.456", "x" * 4500)

    assert result.success
    kwargs = client.chat_update.await_args.kwargs
    assert kwargs["channel"] == "C123"
    assert kwargs["ts"] == "123.456"
    assert len(kwargs["text"]) < adapter.MAX_EDIT_TEXT_LENGTH
    assert "blocks" in kwargs
    assert len(kwargs["blocks"]) == 2
    assert all(block["type"] == "section" for block in kwargs["blocks"])
    assert all(len(block["text"]["text"]) <= 3000 for block in kwargs["blocks"])
    assert sum(len(block["text"]["text"]) for block in kwargs["blocks"]) >= 4400


@pytest.mark.asyncio
async def test_short_edit_stays_plain_text_when_blocks_enabled():
    adapter, client = _make_adapter({"render_long_edits_as_blocks": True})

    result = await adapter.edit_message("C123", "123.456", "short update")

    assert result.success
    kwargs = client.chat_update.await_args.kwargs
    assert kwargs["text"] == "short update"
    assert "blocks" not in kwargs


@pytest.mark.asyncio
async def test_long_edit_is_truncated_when_option_disabled():
    adapter, client = _make_adapter({})

    result = await adapter.edit_message("C123", "123.456", "x" * 4500)

    assert result.success
    kwargs = client.chat_update.await_args.kwargs
    assert len(kwargs["text"]) <= adapter.MAX_EDIT_TEXT_LENGTH
    assert "blocks" not in kwargs
    assert adapter.PROGRESS_MESSAGE_LENGTH == adapter.MAX_EDIT_TEXT_LENGTH


def test_progress_length_expands_when_blocks_enabled():
    adapter, _ = _make_adapter({
        "render_long_edits_as_blocks": True,
        "block_section_char_limit": 2500,
        "block_max_sections": 4,
    })

    assert adapter.PROGRESS_MESSAGE_LENGTH == 10000


def test_yaml_config_maps_block_edit_options_to_env(monkeypatch):
    for key in (
        "SLACK_BLOCK_EDITS",
        "SLACK_BLOCK_EDIT_THRESHOLD",
        "SLACK_BLOCK_SECTION_CHAR_LIMIT",
        "SLACK_BLOCK_MAX_SECTIONS",
    ):
        monkeypatch.delenv(key, raising=False)

    _apply_yaml_config(
        {},
        {
            "render_long_edits_as_blocks": True,
            "block_edit_threshold": 3500,
            "block_section_char_limit": 2900,
            "block_max_sections": 50,
        },
    )

    import os

    assert os.environ["SLACK_BLOCK_EDITS"] == "true"
    assert os.environ["SLACK_BLOCK_EDIT_THRESHOLD"] == "3500"
    assert os.environ["SLACK_BLOCK_SECTION_CHAR_LIMIT"] == "2900"
    assert os.environ["SLACK_BLOCK_MAX_SECTIONS"] == "50"
