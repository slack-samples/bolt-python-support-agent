import asyncio
from unittest.mock import AsyncMock, MagicMock, Mock, patch

import pytest

from agent import casey


@pytest.mark.asyncio
async def test_run_casey_agent_skips_the_run_when_already_stopped():
    stopped = asyncio.Event()
    stopped.set()

    with patch("agent.casey.ClaudeSDKClient") as sdk_client:
        result = await casey.run_casey_agent(
            "hi", session_id="session-1", stopped=stopped
        )

    assert result == ("", "session-1")
    sdk_client.assert_not_called()


@pytest.mark.asyncio
async def test_run_casey_agent_stops_watching_for_the_stop_once_the_run_finishes():
    client = MagicMock(interrupt=AsyncMock(), query=AsyncMock())
    client.__aenter__.return_value = client
    client.receive_response.return_value.__aiter__.return_value = []
    stopped = asyncio.Event()

    with patch("agent.casey.ClaudeSDKClient", return_value=client):
        await casey.run_casey_agent("hi", stopped=stopped)
    stopped.set()
    await asyncio.sleep(0)

    client.interrupt.assert_not_awaited()


@pytest.mark.asyncio
async def test_interrupt_when_stopped_interrupts_the_run():
    client = Mock(interrupt=AsyncMock())
    stopped = asyncio.Event()
    stopped.set()

    await casey._interrupt_when_stopped(client, stopped)

    client.interrupt.assert_awaited_once()
