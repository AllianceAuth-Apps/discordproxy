import argparse
import asyncio
import logging
import os
import signal
from pathlib import Path
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import AsyncMock, Mock, patch

import grpc
from discord.errors import ClientException, LoginFailure

from discordproxy import __title__, __version__
from discordproxy._server import Server, _run_server, main

SERVER_MODULE = "discordproxy._server"

logging.basicConfig(
    filename=Path(__file__).with_suffix(".log"),
    format="%(asctime)s - %(levelname)s - %(module)s:%(funcName)s - %(message)s",
    filemode="w",
)
logger = logging.getLogger()
logger.setLevel(logging.DEBUG)


class TestHandleUncaughtException(TestCase):
    def setUp(self):
        self.server = Server(grpc_server=Mock(), discord_client=Mock())
        patcher = patch.object(self.server, "_create_background_task")
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_should_call_shutdown_for_client_exception(self):
        # given
        mock_loop = Mock(autospec=asyncio.BaseEventLoop)
        exception = LoginFailure()
        context = {"message": str(exception), "exception": exception}
        # when
        with patch.object(self.server, "shutdown", new=Mock()) as mock_shutdown:
            self.server._handle_uncaught_exception(mock_loop, context)
            # then
            self.assertTrue(mock_shutdown.called)

    def test_should_handle_message_only(self):
        # given
        mock_loop = Mock(autospec=asyncio.BaseEventLoop)
        exception = LoginFailure()
        context = {"message": str(exception)}
        # when
        self.server._handle_uncaught_exception(mock_loop, context)
        # then
        self.assertTrue(mock_loop.default_exception_handler.called)

    def test_should_log_client_exception_with_module_logger(self):
        # given
        mock_loop = Mock(autospec=asyncio.BaseEventLoop)
        exception = LoginFailure()
        context = {"message": str(exception), "exception": exception}
        # when
        with (
            patch.object(self.server, "shutdown", new=Mock()),
            self.assertLogs(SERVER_MODULE, level="ERROR") as logs,
        ):
            self.server._handle_uncaught_exception(mock_loop, context)
        # then
        levels = [record.levelname for record in logs.records]
        self.assertEqual(levels, ["ERROR", "CRITICAL"])

    def test_should_log_message_only_with_module_logger(self):
        # given
        mock_loop = Mock(autospec=asyncio.BaseEventLoop)
        context = {"message": "some error"}
        # when
        with self.assertLogs(SERVER_MODULE, level="ERROR") as logs:
            self.server._handle_uncaught_exception(mock_loop, context)
        # then
        self.assertEqual(len(logs.records), 1)
        self.assertIn("some error", logs.records[0].getMessage())

    def test_should_ignore_client_exception_during_shutdown(self):
        # given
        mock_loop = Mock(autospec=asyncio.BaseEventLoop)
        exception = LoginFailure()
        context = {"message": str(exception), "exception": exception}
        self.server._shutting_down = True
        # when
        with (
            patch.object(self.server, "shutdown", new=Mock()) as mock_shutdown,
            self.assertLogs(SERVER_MODULE, level="ERROR") as logs,
        ):
            self.server._handle_uncaught_exception(mock_loop, context)
        # then
        self.assertFalse(mock_shutdown.called)
        self.assertFalse(self.server._client_failed)
        levels = [r.levelname for r in logs.records]
        self.assertEqual(levels, ["ERROR"])


class _SetKeepingTasks(set):
    """Never drops a task, like a lingering reference that delays its GC."""

    def discard(self, element):
        pass


class GrpcServerStub:
    def __init__(self):
        self._stopped = asyncio.Event()
        self.stop_called = False

    def add_insecure_port(self, address):
        pass

    async def start(self):
        pass

    async def stop(self, grace):
        self.stop_called = True
        self._stopped.set()

    async def wait_for_termination(self):
        await self._stopped.wait()


@patch(SERVER_MODULE + ".add_DiscordApiServicer_to_server", new=Mock())
class TestServerRun(IsolatedAsyncioTestCase):
    async def test_should_shut_down_when_discord_login_fails(self):
        # given
        grpc_server = GrpcServerStub()
        discord_client = Mock()
        discord_client.start = AsyncMock(side_effect=LoginFailure())
        discord_client.close = AsyncMock()
        server = Server(grpc_server=grpc_server, discord_client=discord_client)
        # when
        server._background_tasks = _SetKeepingTasks()
        await asyncio.wait_for(server.run("dummy", "localhost:50051"), timeout=2)
        # then
        discord_client.close.assert_awaited()
        self.assertTrue(grpc_server.stop_called)

    async def test_should_report_failure_when_discord_client_fails(self):
        # given
        grpc_server = GrpcServerStub()
        discord_client = Mock()
        discord_client.start = AsyncMock(side_effect=LoginFailure())
        discord_client.close = AsyncMock()
        server = Server(grpc_server=grpc_server, discord_client=discord_client)
        # when
        result = await asyncio.wait_for(
            server.run("dummy", "localhost:50051"), timeout=2
        )
        # then
        self.assertTrue(result)

    async def test_should_report_no_failure_after_clean_shutdown(self):
        # given
        grpc_server = GrpcServerStub()
        discord_client = Mock()
        closed = asyncio.Event()

        async def wait_until_closed(token):
            await closed.wait()

        discord_client.start = wait_until_closed
        discord_client.close = AsyncMock(side_effect=closed.set)
        server = Server(grpc_server=grpc_server, discord_client=discord_client)
        server_task = asyncio.create_task(server.run("dummy", "localhost:50051"))
        await asyncio.sleep(0.1)
        # when
        await server.shutdown()
        result = await asyncio.wait_for(server_task, timeout=2)
        # then
        self.assertFalse(result)

    async def test_should_report_no_failure_when_client_errors_during_shutdown(self):
        # given
        grpc_server = GrpcServerStub()
        discord_client = Mock()
        closed = asyncio.Event()

        async def fail_after_close(token):
            await closed.wait()
            raise RuntimeError("Session is closed")

        discord_client.start = fail_after_close
        discord_client.close = AsyncMock(side_effect=closed.set)
        server = Server(grpc_server=grpc_server, discord_client=discord_client)
        server_task = asyncio.create_task(server.run("dummy", "localhost:50051"))
        await asyncio.sleep(0.1)
        # when
        with self.assertNoLogs(SERVER_MODULE, level=logging.CRITICAL):
            os.kill(os.getpid(), signal.SIGTERM)
            result = await asyncio.wait_for(server_task, timeout=2)
        # then
        self.assertFalse(result)

    async def test_should_report_failure_after_uncaught_client_exception(self):
        # given
        grpc_server = GrpcServerStub()
        discord_client = Mock()
        closed = asyncio.Event()

        async def wait_until_closed(token):
            await closed.wait()

        discord_client.start = wait_until_closed
        discord_client.close = AsyncMock(side_effect=closed.set)
        server = Server(grpc_server=grpc_server, discord_client=discord_client)
        server_task = asyncio.create_task(server.run("dummy", "localhost:50051"))
        await asyncio.sleep(0.1)
        exception = ClientException("boom")
        # when
        asyncio.get_running_loop().call_exception_handler(
            {"message": str(exception), "exception": exception}
        )
        result = await asyncio.wait_for(server_task, timeout=2)
        # then
        self.assertTrue(result)

    async def test_should_not_start_discord_client_after_shutdown_during_startup(self):
        # given
        grpc_server = GrpcServerStub()
        discord_client = Mock()
        discord_client.start = AsyncMock()
        discord_client.close = AsyncMock()
        server = Server(grpc_server=grpc_server, discord_client=discord_client)

        async def start_with_shutdown():
            await server.shutdown()  # e.g. SIGTERM while gRPC is binding

        grpc_server.start = start_with_shutdown
        # when
        result = await asyncio.wait_for(
            server.run("dummy", "localhost:50051"), timeout=2
        )
        # then
        discord_client.start.assert_not_called()
        self.assertFalse(result)

    async def test_should_report_no_failure_when_cancel_is_lost_during_shutdown(self):
        # given
        grpc_server = GrpcServerStub()
        discord_client = Mock()
        closed = asyncio.Event()

        async def ignore_cancel_then_fail(token):
            # Python < 3.12 wait_for can swallow a cancel, see discord.py connect()
            try:
                await closed.wait()
            except asyncio.CancelledError:
                await closed.wait()
            raise RuntimeError("Session is closed")

        discord_client.start = ignore_cancel_then_fail
        discord_client.close = AsyncMock(side_effect=closed.set)
        server = Server(grpc_server=grpc_server, discord_client=discord_client)
        server_task = asyncio.create_task(server.run("dummy", "localhost:50051"))
        await asyncio.sleep(0.1)
        # when
        with self.assertLogs(SERVER_MODULE, level="INFO") as logs:
            await server.shutdown()
            result = await asyncio.wait_for(server_task, timeout=2)
        # then
        self.assertFalse(result)
        levels = [r.levelname for r in logs.records]
        self.assertNotIn("CRITICAL", levels)
        records = [r for r in logs.records if "Session is closed" in r.getMessage()]
        self.assertEqual([r.levelname for r in records], ["WARNING"])

    async def test_should_not_start_after_shutdown(self):
        # given
        discord_client = Mock()
        discord_client.start = AsyncMock()
        discord_client.close = AsyncMock()
        server = Server(grpc_server=grpc.aio.server(), discord_client=discord_client)
        await server.shutdown()
        # when
        result = await asyncio.wait_for(server.run("dummy", "localhost:0"), timeout=2)
        # then
        self.assertFalse(result)
        discord_client.start.assert_not_called()


class TestServerShutdown(IsolatedAsyncioTestCase):
    async def test_should_stop_grpc_server_when_discord_logout_fails(self):
        # given
        grpc_server = GrpcServerStub()
        discord_client = Mock()
        discord_client.close = AsyncMock(side_effect=RuntimeError("logout failed"))
        server = Server(grpc_server=grpc_server, discord_client=discord_client)
        # when
        await server.shutdown()
        # then
        self.assertTrue(grpc_server.stop_called)

    async def test_should_shut_down_only_once_when_called_twice(self):
        # given
        grpc_server = GrpcServerStub()
        discord_client = Mock()
        discord_client.close = AsyncMock()
        server = Server(grpc_server=grpc_server, discord_client=discord_client)
        # when
        await asyncio.gather(server.shutdown(), server.shutdown())
        # then
        discord_client.close.assert_awaited_once()


class TestRunServerFactory(IsolatedAsyncioTestCase):
    async def test_should_run_server_on_address_from_args(self):
        # given
        my_args = argparse.Namespace(host="localhost", port=50051)
        with (
            patch(SERVER_MODULE + ".Server") as mock_server_cls,
            patch(SERVER_MODULE + ".grpc.aio.server") as mock_grpc_server,
            patch(SERVER_MODULE + ".DiscordClient") as mock_discord_client,
        ):
            mock_server = mock_server_cls.return_value
            mock_server.run = AsyncMock(return_value=True)
            # when
            result = await _run_server(token="dummy", my_args=my_args)
        # then
        mock_server_cls.assert_called_once_with(
            grpc_server=mock_grpc_server.return_value,
            discord_client=mock_discord_client.return_value,
        )
        mock_server.run.assert_awaited_once_with("dummy", "localhost:50051")
        self.assertTrue(result)

    async def test_should_log_startup_message(self):
        # given
        my_args = argparse.Namespace(host="localhost", port=50051)
        with (
            patch(SERVER_MODULE + ".Server") as mock_server_cls,
            patch(SERVER_MODULE + ".grpc.aio.server"),
            patch(SERVER_MODULE + ".DiscordClient"),
            self.assertLogs(SERVER_MODULE, level="INFO") as cm,
        ):
            mock_server_cls.return_value.run = AsyncMock(return_value=False)
            # when
            await _run_server(token="dummy", my_args=my_args)
        # then
        self.assertIn(f"Starting {__title__} v{__version__}", cm.output[0])


@patch(SERVER_MODULE + ".setup_server", new=Mock(return_value=("dummy", None)))
class TestMain(TestCase):
    def test_should_exit_with_error_when_discord_client_failed(self):
        # when
        with (
            patch(SERVER_MODULE + "._run_server", new=AsyncMock(return_value=True)),
            self.assertRaises(SystemExit) as cm,
        ):
            main()
        # then
        self.assertEqual(cm.exception.code, 1)

    def test_should_exit_normally_after_clean_shutdown(self):
        # when
        with patch(SERVER_MODULE + "._run_server", new=AsyncMock(return_value=False)):
            main()
        # then: no SystemExit raised
