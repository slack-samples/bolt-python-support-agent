import asyncio
import threading
from unittest.mock import Mock, patch

import pytest
from slack_sdk import WebClient

from agent import CaseyDeps, support_agent


@patch("agent.support_agent.Runner.run_sync")
def test_run_casey_hooks_the_stop_into_the_run(run_sync):
    deps = CaseyDeps(
        client=Mock(WebClient),
        user_id="U123",
        channel_id="C123",
        thread_ts="1.0",
        message_ts="1.0",
    )
    stopped = threading.Event()
    support_agent.run_casey([], deps, stopped)
    assert run_sync.call_args.kwargs["hooks"].stopped is stopped


def test_stop_hooks_raise_before_the_next_model_call_once_stopped():
    stopped = threading.Event()
    stopped.set()

    with pytest.raises(RuntimeError, match="The run was stopped"):
        asyncio.run(support_agent.StopHooks(stopped).on_llm_start(None, None, None, []))
