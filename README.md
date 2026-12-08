<div align="center">

<h1>Discord Proxy</h1>

[![release](https://img.shields.io/pypi/v/discordproxy?label=release)](https://pypi.org/project/discordproxy/)
[![python](https://img.shields.io/pypi/pyversions/discordproxy)](https://pypi.org/project/discordproxy/)
[![CI/CD](https://github.com/AllianceAuth-Apps/discordproxy/actions/workflows/ci-cd.yaml/badge.svg)](https://github.com/AllianceAuth-Apps/discordproxy/actions/workflows/ci-cd.yaml)
[![codecov](https://codecov.io/github/AllianceAuth-Apps/discordproxy/graph/badge.svg?token=MODk6IqJmx)](https://codecov.io/github/AllianceAuth-Apps/discordproxy)
[![docs](https://readthedocs.org/projects/discordproxy/badge/?version=stable)](https://discordproxy.readthedocs.io/en/stable/)
[![license](https://img.shields.io/badge/license-MIT-green)](https://github.com/AllianceAuth-Apps/discordproxy#MIT-1-ov-file)
[![chat](https://img.shields.io/discord/790364535294132234)](https://discord.gg/zmh52wnfvM)

Send Discord messages from any app with a simple gRPC call.

**[Installation](https://discordproxy.readthedocs.io/en/stable/operations.html#installation)** · **[Documentation](https://discordproxy.readthedocs.io/en/stable/)** · **[Discord](https://discord.gg/zmh52wnfvM)**

</div>

## Features

- **Synchronous access**: The proxy handles Discord's websocket API, while apps use simple synchronous gRPC calls
- **Python client**: The package includes a full client for the proxy, so Python apps don't have to deal with gRPC
- **Language agnostic**: Apps in any language with gRPC support can generate their own client from the protobuf definitions
- **Rate limiting**: Requests are held back automatically to stay within Discord's rate limits

## Quick start

```sh
pip install discordproxy
```

Start the server with your bot token (stop it with Ctrl+C):

```sh
discordproxyserver --token "YOUR-BOT-TOKEN"
```

In a second terminal, send a direct message to a user via the proxy:

```sh
discordproxymessage direct 12345678 hello
```

Replace `12345678` with your own user ID. The bot must be installed on a Discord server you are on (see [Create a Discord bot account](https://discordproxy.readthedocs.io/en/stable/operations.html#create-a-discord-bot-account)).

See the [operations guide](https://discordproxy.readthedocs.io/en/stable/operations.html) for running it under supervisor and the [developer guide](https://discordproxy.readthedocs.io/en/stable/development.html) for using it from Python or other languages.

## Used by

- [Discord Notify](https://github.com/AllianceAuth-Apps/aa-discordnotify)
- [Mail Relay](https://github.com/AllianceAuth-Apps/aa-mailrelay)

## Support & Contribution

For bugs and feature requests, please open an [issue](https://github.com/AllianceAuth-Apps/discordproxy/issues). For questions, join our [Discord](https://discord.gg/zmh52wnfvM) server.

Contributions are welcome! Please discuss your idea on Discord first.
