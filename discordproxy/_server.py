"""Server loop for discord proxy."""

import argparse
import asyncio
import functools
import logging
import signal
import sys
import traceback

import grpc
from discord.errors import ClientException

from discordproxy import __title__, __version__
from discordproxy._api import DiscordApi
from discordproxy._config import setup_server
from discordproxy._discord_client import DiscordClient
from discordproxy.discord_api_pb2_grpc import add_DiscordApiServicer_to_server

logger = logging.getLogger(__name__)

# The event loop keeps only weak references to tasks.
_background_tasks: set[asyncio.Task] = set()
# Shutdown cancels it, because it can fail spuriously while the client closes.
_client_task: asyncio.Task | None = None


async def run_server(
    token: str,
    my_args: argparse.Namespace,
    grpc_server: grpc.aio.server = None,
    discord_client: DiscordClient = None,
) -> bool:
    """Run the server until it is shutdown and report whether the Discord client failed."""
    global _client_task  # noqa: PLW0603
    _client_task = None
    # init server
    if not grpc_server:
        grpc_server = grpc.aio.server()
    if not discord_client:
        discord_client = DiscordClient()
    add_DiscordApiServicer_to_server(DiscordApi(discord_client), grpc_server)
    listen_addr = f"{my_args.host}:{my_args.port}"
    grpc_server.add_insecure_port(listen_addr)
    _setup_handlers(grpc_server=grpc_server, discord_client=discord_client)
    # start the server
    await grpc_server.start()
    logger.info("Started gRPC server on %s", listen_addr)
    client_task = _client_task = _create_background_task(discord_client.start(token))
    client_task.add_done_callback(
        functools.partial(
            _handle_discord_client_done,
            grpc_server=grpc_server,
            discord_client=discord_client,
        )
    )
    await grpc_server.wait_for_termination()
    # server has been shut down
    logger.info("gRPC server has shut down")
    return (
        client_task.done()
        and not client_task.cancelled()
        and client_task.exception() is not None
    )


def _setup_handlers(grpc_server: grpc.aio.server, discord_client: DiscordClient):
    """Setup signal and exception handlers for the event loop."""
    loop = asyncio.get_running_loop()
    signals = (signal.SIGHUP, signal.SIGTERM, signal.SIGINT)
    for my_signal in signals:
        loop.add_signal_handler(
            my_signal,
            lambda s=my_signal: _create_background_task(
                _shutdown_server(grpc_server, discord_client, s)
            ),
        )
    custom_exception_handler = functools.partial(
        _handle_uncaught_exception,
        grpc_server=grpc_server,
        discord_client=discord_client,
    )
    loop.set_exception_handler(custom_exception_handler)


def _handle_uncaught_exception(
    loop, context: dict, grpc_server: grpc.aio.server, discord_client: DiscordClient
):
    """Handle all uncaught exceptions raised from tasks."""
    msg = context.get("exception", context["message"])
    if isinstance(msg, Exception):
        traceback_str = "".join(traceback.format_tb(msg.__traceback__))
        logger.error("Uncaught exception: %s\n%s", msg, traceback_str)
    else:
        logger.error("Uncaught exception: %s", msg)
    if isinstance(msg, ClientException):
        logger.critical("Shutting down due to Discord client error: %s", msg)
        _create_background_task(
            _shutdown_server(grpc_server=grpc_server, discord_client=discord_client)
        )
    else:
        loop.default_exception_handler(context)


def _handle_discord_client_done(
    task: asyncio.Task, grpc_server: grpc.aio.server, discord_client: DiscordClient
) -> None:
    """Shut down when the Discord client dies, since every request would fail."""
    if task.cancelled():
        return
    exc = task.exception()
    if exc is None:
        return
    logger.critical("Shutting down due to Discord client error: %r", exc)
    _create_background_task(
        _shutdown_server(grpc_server=grpc_server, discord_client=discord_client)
    )


def _create_background_task(coro) -> asyncio.Task:
    """Start a task and keep it from being garbage collected while it runs."""
    task = asyncio.create_task(coro)
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)
    return task


async def _shutdown_server(
    grpc_server: grpc.aio.server,
    discord_client: DiscordClient,
    my_signal: signal.Signals | None = None,
) -> None:
    """Perform a graceful server shutdown."""
    if my_signal:
        logger.info("Received shutdown signal: %s", my_signal)
    if _client_task:
        # discord.py's reconnect loop can fail with "Session is closed"
        # while close() runs, which is no error.
        _client_task.cancel()
    logger.info("Logging out from Discord...")
    try:
        await discord_client.close()
    except Exception:
        logger.exception("Failed to log out from Discord")
    logger.info("Shutting down gRPC service...")
    await grpc_server.stop(0)


def main() -> None:
    """Start up the server."""
    logger.info("Starting %s v%s...", __title__, __version__)
    token, my_args = setup_server(sys.argv[1:])
    if asyncio.run(run_server(token=token, my_args=my_args)):
        sys.exit(1)


if __name__ == "__main__":
    main()
