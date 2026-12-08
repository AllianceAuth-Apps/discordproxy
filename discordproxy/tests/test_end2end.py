import asyncio
import logging
from pathlib import Path
from unittest import IsolatedAsyncioTestCase

import grpc

from discordproxy._server import Server
from discordproxy.discord_api_pb2 import (
    SendChannelMessageRequest,
    SendDirectMessageRequest,
)
from discordproxy.discord_api_pb2_grpc import DiscordApiStub
from discordproxy.exceptions import DiscordProxyHttpError, to_discord_proxy_exception

from .stubs import DiscordClientStub

logging.basicConfig(
    filename=Path(__file__).with_suffix(".log"),
    format="%(asctime)s - %(levelname)s - %(module)s:%(funcName)s - %(message)s",
    filemode="w",
)
logger = logging.getLogger()
logger.setLevel(logging.DEBUG)


class TestEnd2End(IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.host = "localhost"
        self.port = 50051
        self.target = f"{self.host}:{self.port}"
        token = "dummy"
        self.server = Server(
            grpc_server=grpc.aio.server(), discord_client=DiscordClientStub()
        )
        self.server_task = asyncio.create_task(self.server.run(token, self.target))
        await asyncio.sleep(1)

    async def asyncTearDown(self) -> None:
        await self.server.shutdown()
        # surfaces any exception raised inside Server.run
        await asyncio.wait_for(self.server_task, timeout=5)

    async def test_should_send_direct_message_to_server(self):
        # given
        async with grpc.aio.insecure_channel(self.target) as grpc_channel:
            client = DiscordApiStub(grpc_channel)
            request = SendDirectMessageRequest(user_id=1001, content="content")
            # when
            response = await client.SendDirectMessage(request, timeout=5)
        # then
        self.assertEqual(response.message.channel_id, 2010)
        self.assertEqual(response.message.content, "content")

    async def test_should_send_direct_message_to_channel(self):
        # given
        async with grpc.aio.insecure_channel(self.target) as grpc_channel:
            client = DiscordApiStub(grpc_channel)
            request = SendChannelMessageRequest(channel_id=2001, content="content")
            # when
            response = await client.SendChannelMessage(request, timeout=5)
        # then
        self.assertEqual(response.message.channel_id, 2001)
        self.assertEqual(response.message.content, "content")

    async def test_should_raise_http_exception_when_not_found(self):
        # given
        async with grpc.aio.insecure_channel(self.target) as grpc_channel:
            client = DiscordApiStub(grpc_channel)
            request = SendDirectMessageRequest(user_id=1234, content="content")
            # when/then
            try:
                await client.SendDirectMessage(request, timeout=5)
            except Exception as ex:
                with self.assertRaises(DiscordProxyHttpError):
                    raise to_discord_proxy_exception(ex) from ex

    async def test_should_raise_http_exception_when_forbidden(self):
        # given
        async with grpc.aio.insecure_channel(self.target) as grpc_channel:
            client = DiscordApiStub(grpc_channel)
            request = SendChannelMessageRequest(channel_id=2100, content="content")
            # when/then
            try:
                await client.SendChannelMessage(request, timeout=5)
            except Exception as ex:
                with self.assertRaises(DiscordProxyHttpError):
                    raise to_discord_proxy_exception(ex) from ex
