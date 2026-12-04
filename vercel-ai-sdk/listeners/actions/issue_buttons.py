from logging import Logger

from slack_bolt.context.ack.async_ack import AsyncAck
from slack_sdk.web.async_client import AsyncWebClient

from listeners.views.issue_modal_builder import build_issue_modal


async def handle_issue_button(
    ack: AsyncAck, body: dict, client: AsyncWebClient, logger: Logger
):
    """Open the issue submission modal when a category button is clicked."""
    await ack()

    try:
        category = body["actions"][0]["value"]
        trigger_id = body["trigger_id"]
        modal = build_issue_modal(category)
        await client.views_open(trigger_id=trigger_id, view=modal)
    except Exception:
        logger.exception("Failed to open issue modal")
