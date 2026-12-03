from unittest.mock import Mock, patch

import pytest
from pydantic_ai import CancellationToken, RunCancelled
from pydantic_ai.models.test import TestModel
from slack_sdk import WebClient

from agent import CaseyDeps, casey


def test_run_casey_passes_the_stop_button_token_to_the_run():
    deps = CaseyDeps(
        client=Mock(WebClient),
        user_id="U123",
        channel_id="C123",
        thread_ts="1.0",
        message_ts="1.0",
    )
    token = CancellationToken()
    token.cancel()
    with (
        patch("agent.casey.get_model", return_value=TestModel()),
        pytest.raises(RunCancelled),
    ):
        casey.run_casey("hi", deps, cancellation_token=token)
