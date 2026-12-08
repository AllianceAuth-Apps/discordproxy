import asyncio
import logging
import os
import signal
from collections import namedtuple
from pathlib import Path
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import AsyncMock, Mock, patch

from discord.errors import LoginFailure

from discordproxy._server import (
    _handle_uncaught_exception,
    _shutdown_server,
    main,
    run_server,
)

SERVER_MODULE = "discordproxy._server"

MyArgsStub = namedtuple("MyArgsStub", ["host", "port"])

logging.basicConfig(
    filename=Path(__file__).with_suffix(".log"),
    format="%(asctime)s - %(levelname)s - %(module)s:%(funcName)s - %(message)s",
    filemode="w",
)
logger = logging.getLogger()
logger.setLevel(logging.DEBUG)


@patch(SERVER_MODULE + "._background_tasks", new_callable=set)
@patch(SERVER_MODULE + ".asyncio", autospec=True)
class TestHandleUncaughtException(TestCase):
    def test_should_call_shutdown_for_client_exception(
        self, mock_asyncio, mock_background_tasks
    ):
        # given
        mock_loop = Mock(autospec=asyncio.BaseEventLoop)
        exception = LoginFailure()
        context = {"message": str(exception), "exception": exception}
        grpc_server = Mock()
        discord_client = Mock()
        # when
        with patch(
            SERVER_MODULE + "._shutdown_server", spec=True, new=Mock()
        ) as mock_shutdown_server:
            _handle_uncaught_exception(
                mock_loop,
                context,
                grpc_server=grpc_server,
                discord_client=discord_client,
            )
            # then
            self.assertTrue(mock_shutdown_server.called)

    def test_should_handle_message_only(self, mock_asyncio, mock_background_tasks):
        # given
        mock_loop = Mock(autospec=asyncio.BaseEventLoop)
        exception = LoginFailure()
        context = {"message": str(exception)}
        mock_grpc_server = Mock()
        mock_discord_client = Mock()
        # when
        _handle_uncaught_exception(
            mock_loop,
            context,
            grpc_server=mock_grpc_server,
            discord_client=mock_discord_client,
        )
        # then
        self.assertTrue(mock_loop.default_exception_handler.called)

    def test_should_log_client_exception_with_module_logger(
        self, mock_asyncio, mock_background_tasks
    ):
        # given
        mock_loop = Mock(autospec=asyncio.BaseEventLoop)
        exception = LoginFailure()
        context = {"message": str(exception), "exception": exception}
        # when
        with (
            patch(SERVER_MODULE + "._shutdown_server", spec=True, new=Mock()),
            self.assertLogs(SERVER_MODULE, level="ERROR") as logs,
        ):
            _handle_uncaught_exception(
                mock_loop, context, grpc_server=Mock(), discord_client=Mock()
            )
        # then
        levels = [record.levelname for record in logs.records]
        self.assertEqual(levels, ["ERROR", "CRITICAL"])

    def test_should_log_message_only_with_module_logger(
        self, mock_asyncio, mock_background_tasks
    ):
        # given
        mock_loop = Mock(autospec=asyncio.BaseEventLoop)
        context = {"message": "some error"}
        # when
        with self.assertLogs(SERVER_MODULE, level="ERROR") as logs:
            _handle_uncaught_exception(
                mock_loop, context, grpc_server=Mock(), discord_client=Mock()
            )
        # then
        self.assertEqual(len(logs.records), 1)
        self.assertIn("some error", logs.records[0].getMessage())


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
class TestRunServer(IsolatedAsyncioTestCase):
    async def test_should_shut_down_when_discord_login_fails(self):
        # given
        grpc_server = GrpcServerStub()
        discord_client = Mock()
        discord_client.start = AsyncMock(side_effect=LoginFailure())
        discord_client.close = AsyncMock()
        my_args = MyArgsStub(host="localhost", port=50051)
        # when
        with patch(SERVER_MODULE + "._background_tasks", new=_SetKeepingTasks()):
            await asyncio.wait_for(
                run_server(
                    token="dummy",
                    my_args=my_args,
                    grpc_server=grpc_server,
                    discord_client=discord_client,
                ),
                timeout=2,
            )
        # then
        discord_client.close.assert_awaited()
        self.assertTrue(grpc_server.stop_called)

    async def test_should_report_failure_when_discord_client_fails(self):
        # given
        grpc_server = GrpcServerStub()
        discord_client = Mock()
        discord_client.start = AsyncMock(side_effect=LoginFailure())
        discord_client.close = AsyncMock()
        my_args = MyArgsStub(host="localhost", port=50051)
        # when
        result = await asyncio.wait_for(
            run_server(
                token="dummy",
                my_args=my_args,
                grpc_server=grpc_server,
                discord_client=discord_client,
            ),
            timeout=2,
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
        my_args = MyArgsStub(host="localhost", port=50051)
        server_task = asyncio.create_task(
            run_server(
                token="dummy",
                my_args=my_args,
                grpc_server=grpc_server,
                discord_client=discord_client,
            )
        )
        await asyncio.sleep(0.1)
        # when
        await _shutdown_server(grpc_server=grpc_server, discord_client=discord_client)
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
        my_args = MyArgsStub(host="localhost", port=50051)
        server_task = asyncio.create_task(
            run_server(
                token="dummy",
                my_args=my_args,
                grpc_server=grpc_server,
                discord_client=discord_client,
            )
        )
        await asyncio.sleep(0.1)
        # when
        with self.assertNoLogs(SERVER_MODULE, level=logging.CRITICAL):
            os.kill(os.getpid(), signal.SIGTERM)
            result = await asyncio.wait_for(server_task, timeout=2)
        # then
        self.assertFalse(result)


class TestShutdownServer(IsolatedAsyncioTestCase):
    async def test_should_stop_grpc_server_when_discord_logout_fails(self):
        # given
        grpc_server = GrpcServerStub()
        discord_client = Mock()
        discord_client.close = AsyncMock(side_effect=RuntimeError("logout failed"))
        # when
        await _shutdown_server(grpc_server=grpc_server, discord_client=discord_client)
        # then
        self.assertTrue(grpc_server.stop_called)


@patch(SERVER_MODULE + ".setup_server", new=Mock(return_value=("dummy", None)))
class TestMain(TestCase):
    def test_should_exit_with_error_when_discord_client_failed(self):
        # when
        with (
            patch(SERVER_MODULE + ".run_server", new=AsyncMock(return_value=True)),
            self.assertRaises(SystemExit) as cm,
        ):
            main()
        # then
        self.assertEqual(cm.exception.code, 1)

    def test_should_exit_normally_after_clean_shutdown(self):
        # when
        with patch(SERVER_MODULE + ".run_server", new=AsyncMock(return_value=False)):
            main()
        # then: no SystemExit raised
