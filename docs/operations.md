# Operations Guide

## Installation

### Alliance Auth installation

This section describes how to install Discord Proxy into an existing Alliance Auth installation.

#### Bare metal

```{eval-rst}
.. note::
    This guide assumed a default installation according to the official Auth installation guide.
```

Login as root user, activate your venv and navigate to your Auth main folder:

```bash
cd /home/allianceserver/myauth
```

Install discordproxy from PyPI into the venv:

```bash
pip install discordproxy
```

Add Discord Proxy to your supervisor configuration for Auth.

Edit supervisor.conf in your current folder and add the below section. Make sure to replace `YOUR-BOT-TOKEN` with your current Discord bot token:

```ini
[program:discordproxy]
command=/home/allianceserver/venv/auth/bin/discordproxyserver --token "YOUR-BOT-TOKEN"
directory=/home/allianceserver/myauth/log
user=allianceserver
numprocs=1
autostart=true
autorestart=true
stopwaitsecs=120
stdout_logfile=/home/allianceserver/myauth/log/discordproxy.log
redirect_stderr=true
```

```{eval-rst}
.. note::
    We do not recommend adding discordproxy to your myauth group, since it does not require to be restarted after myauth configuration changes like the other programs in that group.
```

Reload supervisor to activate the changes and start Discord Proxy:

```bash
supervisorctl reload
```

To verify Discord Proxy is up and running you can check it's status:

```bash
supervisorctl status discordproxy
```

It should say "RUNNING".

To verify your installation was successful we recommend to [test your server](#test-discord-proxy-server).

#### Docker AA4

```{eval-rst}
.. note::
    This section is a draft. We welcome any feedback on how to complete it.
```

The new way of running discordproxy in AA 4.x is with a small container build via macros:

```text
allianceauth_discordproxy:
container_name: allianceauth_discordproxy
<<: [*allianceauth-base]
entrypoint: [
    "/home/allianceauth/.local/bin/discordproxyserver",
    "--host",
    "0.0.0.0",
    "--token",
    "${DISCORD_BOT_TOKEN}"
]
```

### Stand-alone installation

This section describes how to install Discord Proxy as standalone server.

#### Create a Discord bot account

Follow [this guide](https://discordpy.readthedocs.io/en/latest/discord.html) to create your Discord bot:

1. Create a Discord application for your bot
2. Invite your bot to your Discord server

#### Install discordproxy on your server

Create a service user and switch to that user:

```bash
sudo adduser --disabled-login discordproxy
sudo su discordproxy
```

Setup a virtual environment for the server, activate it and update key packages:

```bash
cd /home/discordproxy
python3 -m venv venv
source venv/bin/activate
```

Update and install basic packages:

```bash
pip install -U pip
pip install wheel setuptools
```

Install discordproxy from PyPI into the venv:

```bash
pip install discordproxy
```

#### Add discordproxy to supervisor

Create a supervisor configuration file - `/home/discordproxy/discordproxyserver.conf` - with the below template:

```ini
[program:discordproxy]
command=/home/discordproxy/venv/bin/discordproxyserver --token "YOUR-BOT-TOKEN"
directory=/home/discordproxy
user=discordproxy
numprocs=1
autostart=true
autorestart=true
stopwaitsecs=120
stdout_logfile=/home/discordproxy/discordproxy.log
redirect_stderr=true
```

Add discordproxy to your supervisor configuration and restart supervisor to activate the change:

```bash
ln -s /home/discordproxy/discordproxyserver.conf /etc/supervisor/conf.d
supervisorctl reload
```

To verify your installation was successful we recommend to [test your server](#test-discord-proxy-server).

### Test Discord Proxy server

To verify your Discord Proxy server is up and running send a direct message to yourself with the CLI tool (replace the number below with your own user ID):

```bash
discordproxymessage direct 12345678 "test"
```

```{eval-rst}
.. hint::
    Here is how you can find IDs on your Discord server: `Where can I find my User/Server/Message ID? <https://support.discord.com/hc/en-us/articles/206346498-Where-can-I-find-my-User-Server-Message-ID->`_
```

## Server configuration

Discord Proxy is designed to run via [supervisor](https://pypi.org/project/supervisor/) and can be configured with the below arguments. It comes with sensible defaults and will in most cases only need the Discord bot token to operate.

To configure your server just add/modify one of the below parameters in the respective command line of your supervisor configuration:

```text
usage: discordproxyserver [-h] [--token TOKEN] [--host HOST] [--port PORT]
                          [--log-level {DEBUG,INFO,WARN,ERROR,CRITICAL}]
                          [--version]

Server with HTTP API for sending messages to Discord

options:
  -h, --help            show this help message and exit
  --token TOKEN         Discord bot token. Can alternatively be specified as
                        environment variable DISCORD_BOT_TOKEN. (default:
                        None)
  --host HOST           server host address (default: 127.0.0.1)
  --port PORT           server port (default: 50051)
  --log-level {DEBUG,INFO,WARN,ERROR,CRITICAL}
                        Log level of the log written to stdout (default: INFO)
  --version             show the program version and exit
```

```{eval-rst}
.. note::
    The arguments ``--log-console-level``, ``--log-file-level`` and ``--log-file-path`` are deprecated, have no effect and will be removed in a future release. Use ``--log-level`` instead.
```

## Logging

Discord Proxy writes its log to stdout. Where the log ends up depends on how you run the server:

- **supervisor**: In the file given by `stdout_logfile` in your supervisor configuration, e.g. `discordproxy.log` with the templates above. Supervisor also rotates this file (see `stdout_logfile_maxbytes` and `stdout_logfile_backups`). If `stdout_logfile` is not set, supervisor writes the log to a temporary file in `/var/log/supervisor/`, which is deleted when supervisor restarts.
- **Docker**: In the container log, e.g. `docker logs allianceauth_discordproxy`.
- **systemd**: If you run Discord Proxy as a systemd service, in the journal of that service, e.g. `journalctl -u YOUR-SERVICE-NAME`.

You can change how much is logged with `--log-level`. The default is `INFO`.

```{eval-rst}
.. hint::
    With the templates above, ``redirect_stderr=true`` makes supervisor write error output like tracebacks to the same file as the log.
```

## Tools

Discord Proxy comes with a simple tool for sending messages to your Discord server from the command line. The main purpose of this tool is to check that the server is functioning correctly.

Here is how to send a direct message to a user:

```bash
discordproxymessage direct 12345678 "hi!"
```

The number is the user ID of the user to sent a message to. For more information run the command with the `-h` option.
