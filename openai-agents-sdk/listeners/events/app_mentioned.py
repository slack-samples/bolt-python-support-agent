import re
from logging import Logger

from slack_bolt import BoltContext, Say, SayStream
from slack_sdk import WebClient

from agent import CaseyDeps, run_casey
from listeners.views.feedback_builder import build_feedback_blocks
from thread_context import conversation_store, run_store


def handle_app_mentioned(
    client: WebClient,
    context: BoltContext,
    event: dict,
    logger: Logger,
    say: Say,
    say_stream: SayStream,
):
    """Handle @Casey mentions in channels."""
    stopped = run_store.start(
        context.channel_id, event.get("thread_ts") or event["ts"], event["ts"]
    )
    try:
        channel_id = context.channel_id
        text = event.get("text", "")
        thread_ts = event.get("thread_ts") or event["ts"]
        user_id = context.user_id

        # Strip the bot mention from the text
        cleaned_text = re.sub(r"<@[A-Z0-9]+>", "", text).strip()

        if not cleaned_text:
            say(
                text="Hey there! How can I help you? Describe your IT issue and I'll do my best to assist.",
                thread_ts=thread_ts,
            )
            return

        # Add eyes reaction only to the first message (not threaded replies)
        if not event.get("thread_ts"):
            client.reactions_add(
                channel=channel_id,
                timestamp=event["ts"],
                name="eyes",
            )

        client.agents_sessions_setStatus(
            channel_id=channel_id, thread_ts=thread_ts, status="processing"
        )

        # Get conversation history
        history = conversation_store.get_history(channel_id, thread_ts, context.user_id)

        # Build input for the agent
        if history:
            input_items = history + [{"role": "user", "content": cleaned_text}]
        else:
            input_items = cleaned_text

        # Run the agent
        deps = CaseyDeps(
            client=client,
            user_id=user_id,
            channel_id=channel_id,
            thread_ts=thread_ts,
            message_ts=event["ts"],
            user_token=context.user_token,
        )
        result = run_casey(input_items, deps, stopped=stopped)
        if stopped.is_set():
            return

        # Stream response in thread with feedback buttons
        streamer = say_stream()
        streamer.append(markdown_text=result.final_output)
        feedback_blocks = build_feedback_blocks()
        streamer.stop(blocks=feedback_blocks)

        # Store conversation history
        conversation_store.set_history(
            channel_id, thread_ts, context.user_id, result.to_input_list()
        )

    except Exception as e:
        if stopped.is_set():
            return
        logger.exception("Failed to handle app mention")
        try:
            say(
                text=f":warning: Something went wrong! ({e})",
                thread_ts=event.get("thread_ts") or event["ts"],
            )
        finally:
            client.agents_sessions_setStatus(
                channel_id=context.channel_id,
                thread_ts=event.get("thread_ts") or event["ts"],
                status="active",
            )
    finally:
        run_store.finish(
            context.channel_id, event.get("thread_ts") or event["ts"], stopped
        )
