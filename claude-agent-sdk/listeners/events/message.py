from logging import Logger

from slack_bolt.context.async_context import AsyncBoltContext
from slack_bolt.context.say.async_say import AsyncSay
from slack_bolt.context.say_stream.async_say_stream import AsyncSayStream
from slack_sdk.web.async_client import AsyncWebClient

from agent import CaseyDeps, run_casey_agent
from listeners.views.feedback_builder import build_feedback_blocks
from thread_context import run_store, session_store


async def handle_message(
    client: AsyncWebClient,
    context: AsyncBoltContext,
    event: dict,
    logger: Logger,
    say: AsyncSay,
    say_stream: AsyncSayStream,
):
    """Handle messages sent to Casey via DM or in threads the bot is part of."""
    # Issue submissions are posted by the bot with metadata so the message
    # handler can run the agent on behalf of the original user.
    is_issue_submission = (
        event.get("metadata", {}).get("event_type") == "issue_submission"
    )

    # Skip message subtypes (edits, deletes, etc.) and bot messages that
    # are not issue submissions.
    if event.get("subtype"):
        return
    if event.get("bot_id") and not is_issue_submission:
        return

    is_dm = event.get("channel_type") == "im"
    is_thread_reply = event.get("thread_ts") is not None

    if is_dm:
        pass
    elif is_thread_reply:
        if f"<@{context.bot_user_id}>" in event.get("text", ""):
            return
        own_session = session_store.get_session(
            context.channel_id, event["thread_ts"], context.user_id
        )
        if own_session is None:
            return
    else:
        # Top-level channel messages are handled by app_mentioned
        return

    stopped = run_store.start(
        context.channel_id, event.get("thread_ts") or event["ts"], event["ts"]
    )
    try:
        channel_id = context.channel_id
        text = event.get("text", "")
        thread_ts = event.get("thread_ts") or event["ts"]

        # For issue submissions the bot posted the message, so the real
        # user_id comes from the metadata rather than the event context.
        if is_issue_submission:
            user_id = event["metadata"]["event_payload"]["user_id"]
        else:
            user_id = context.user_id

        # Get session ID for conversation context
        existing_session_id = session_store.get_session(channel_id, thread_ts, user_id)

        # Add eyes reaction only to the first message (DMs only — channel
        # threads already have the reaction from the initial app_mention)
        if is_dm and not existing_session_id:
            await client.reactions_add(
                channel=channel_id,
                timestamp=event["ts"],
                name="eyes",
            )

        await client.agents_sessions_setStatus(
            channel_id=channel_id, thread_ts=thread_ts, status="processing"
        )

        # Run the agent with deps for tool access
        deps = CaseyDeps(
            client=client,
            user_id=user_id,
            channel_id=channel_id,
            thread_ts=thread_ts,
            message_ts=event["ts"],
            user_token=context.user_token,
        )
        response_text, new_session_id = await run_casey_agent(
            text, session_id=existing_session_id, deps=deps, stopped=stopped
        )
        if stopped.is_set():
            return

        # Stream response in thread with feedback buttons
        streamer = await say_stream()
        await streamer.append(markdown_text=response_text)
        feedback_blocks = build_feedback_blocks()
        await streamer.stop(blocks=feedback_blocks)

        # Store session ID for future context
        if new_session_id:
            session_store.set_session(channel_id, thread_ts, user_id, new_session_id)

    except Exception as e:
        if stopped.is_set():
            return
        logger.exception("Failed to handle message")
        try:
            await say(
                text=f":warning: Something went wrong! ({e})",
                thread_ts=event.get("thread_ts") or event.get("ts"),
            )
        finally:
            await client.agents_sessions_setStatus(
                channel_id=context.channel_id,
                thread_ts=event.get("thread_ts") or event["ts"],
                status="active",
            )
    finally:
        run_store.finish(
            context.channel_id, event.get("thread_ts") or event["ts"], stopped
        )
