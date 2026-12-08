"""Server loop for discord proxy."""

import argparse
import asyncio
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


class Server:
    """Serve the Discord API over gRPC until shut down."""

    def __init__(self, grpc_server: grpc.aio.Server, discord_client: DiscordClient):
        self._grpc_server = grpc_server
        self._discord_client = discord_client
        # The event loop keeps only weak references to tasks.
        self._background_tasks: set[asyncio.Task] = set()
        # Shutdown cancels it, because it can fail spuriously while the client closes.
        self._client_task: asyncio.Task | None = None
        self._client_failed = False
        self._shutting_down = False

    async def run(self, token: str, listen_addr: str) -> bool:
        """Run the server until it is shutdown and report whether the Discord client failed."""
        if self._shutting_down:
            return False  # shut down before it started
        add_DiscordApiServicer_to_server(
            DiscordApi(self._discord_client), self._grpc_server
        )
        self._grpc_server.add_insecure_port(listen_addr)
        self._setup_handlers()
        # start the server
        await self._grpc_server.start()
        logger.info("Started gRPC server on %s", listen_addr)
        if not self._shutting_down:
            self._client_task = self._create_background_task(
                self._discord_client.start(token)
            )
            self._client_task.add_done_callback(self._handle_discord_client_done)
        await self._grpc_server.wait_for_termination()
        # server has been shut down
        logger.info("gRPC server has shut down")
        return self._client_failed

    async def shutdown(self, my_signal: signal.Signals | None = None) -> None:
        """Perform a graceful server shutdown."""
        if self._shutting_down:
            return
        self._shutting_down = True
        if my_signal:
            logger.info("Received shutdown signal: %s", my_signal)
        if self._client_task:
            # discord.py's reconnect loop can fail with "Session is closed"
            # while close() runs, which is no error.
            self._client_task.cancel()
        logger.info("Logging out from Discord...")
        try:
            await self._discord_client.close()
        except Exception:
            logger.exception("Failed to log out from Discord")
        logger.info("Shutting down gRPC service...")
        await self._grpc_server.stop(0)

    def _setup_handlers(self) -> None:
        """Setup signal and exception handlers for the event loop."""
        loop = asyncio.get_running_loop()
        signals = (signal.SIGHUP, signal.SIGTERM, signal.SIGINT)
        for my_signal in signals:
            loop.add_signal_handler(
                my_signal,
                lambda s=my_signal: self._create_background_task(self.shutdown(s)),
            )
        loop.set_exception_handler(self._handle_uncaught_exception)

    def _handle_uncaught_exception(self, loop, context: dict) -> None:
        """Handle all uncaught exceptions raised from tasks."""
        msg = context.get("exception", context["message"])
        if isinstance(msg, Exception):
            traceback_str = "".join(traceback.format_tb(msg.__traceback__))
            logger.error("Uncaught exception: %s\n%s", msg, traceback_str)
        else:
            logger.error("Uncaught exception: %s", msg)
        if isinstance(msg, ClientException):
            if self._shutting_down:
                return  # the client is closing, so this is no failure
            logger.critical("Shutting down due to Discord client error: %s", msg)
            self._client_failed = True
            self._create_background_task(self.shutdown())
        else:
            loop.default_exception_handler(context)

    def _handle_discord_client_done(self, task: asyncio.Task) -> None:
        """Shut down when the Discord client dies, since every request would fail."""
        if task.cancelled():
            return
        exc = task.exception()
        if exc is None:
            return
        if self._shutting_down:
            logger.warning("Discord client stopped with error during shutdown: %r", exc)
            return
        logger.critical("Shutting down due to Discord client error: %r", exc)
        self._client_failed = True
        self._create_background_task(self.shutdown())

    def _create_background_task(self, coro) -> asyncio.Task:
        """Start a task and keep it from being garbage collected while it runs."""
        task = asyncio.create_task(coro)
        self._background_tasks.add(task)
        task.add_done_callback(self._background_tasks.discard)
        return task


async def _run_server(token: str, my_args: argparse.Namespace) -> bool:
    """Run a server with real gRPC and Discord clients."""
    server = Server(grpc_server=grpc.aio.server(), discord_client=DiscordClient())
    return await server.run(token, f"{my_args.host}:{my_args.port}")


def main() -> None:
    """Start up the server."""
    logger.info("Starting %s v%s...", __title__, __version__)
    token, my_args = setup_server(sys.argv[1:])
    if asyncio.run(_run_server(token=token, my_args=my_args)):
        sys.exit(1)


if __name__ == "__main__":
    main()
