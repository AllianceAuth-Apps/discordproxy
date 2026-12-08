"""Configure discordproxy server."""

import argparse
import logging
import logging.config
import os
import sys

from . import __version__, _constants

_LOG_LEVELS = ["DEBUG", "INFO", "WARN", "ERROR", "CRITICAL"]

logger = logging.getLogger(__name__)


def setup_server(args_list: list) -> tuple[str, argparse.Namespace]:
    """Parse all command line arguments and configures logging."""
    my_args = _parse_args(args_list)
    token = (
        os.environ.get("DISCORD_BOT_TOKEN") if my_args.token is None else my_args.token
    )
    if not token:
        sys.exit("ERROR: No Discord bot token provided")
    logging.config.dictConfig(_logging_config(my_args))
    _warn_about_deprecated_args(my_args)
    return token, my_args


def _parse_args(args_list: list) -> argparse.Namespace:
    """Return parsed command line arguments."""
    my_arg_parser = argparse.ArgumentParser(
        description="Server with HTTP API for sending messages to Discord",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    my_arg_parser.add_argument(
        "--token",
        help=(
            "Discord bot token. Can alternatively be specified as "
            "environment variable DISCORD_BOT_TOKEN."
        ),
    )
    my_arg_parser.add_argument(
        "--host", default=_constants.DEFAULT_HOST, help="server host address"
    )
    my_arg_parser.add_argument(
        "--port", type=int, default=_constants.DEFAULT_PORT, help="server port"
    )
    my_arg_parser.add_argument(
        "--log-level",
        default="INFO",
        help="Log level of the log written to stdout",
        choices=_LOG_LEVELS,
    )
    my_arg_parser.add_argument(
        "--version",
        help="show the program version and exit",
        action="version",
        version=__version__,
    )
    # Deprecated: kept so existing supervisor commands still start
    my_arg_parser.add_argument(
        "--log-console-level", choices=_LOG_LEVELS, help=argparse.SUPPRESS
    )
    my_arg_parser.add_argument(
        "--log-file-level", choices=_LOG_LEVELS, help=argparse.SUPPRESS
    )
    my_arg_parser.add_argument("--log-file-path", help=argparse.SUPPRESS)
    return my_arg_parser.parse_args(args_list)


def _logging_config(my_args: argparse.Namespace) -> dict:
    """Generate logging configuration based on parsed args."""
    return {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {
            "console": {"format": "%(asctime)s %(levelname)s %(message)s"},
        },
        "handlers": {
            "console": {
                "level": my_args.log_level,
                "formatter": "console",
                "class": "logging.StreamHandler",
                "stream": "ext://sys.stdout",  # Default is stderr
            },
        },
        "loggers": {
            "": {  # root logger
                "handlers": ["console"],
                "level": "DEBUG",
                "propagate": False,
            },
            "discord": {  # discord.py library
                "handlers": ["console"],
                "level": "DEBUG",
                "propagate": False,
            },
        },
    }


def _warn_about_deprecated_args(my_args: argparse.Namespace) -> None:
    for arg in ["log_console_level", "log_file_level", "log_file_path"]:
        if getattr(my_args, arg) is not None:
            name = "--" + arg.replace("_", "-")
            logger.warning(
                "%s is deprecated and has no effect: logs are written to stdout, "
                "use --log-level to set the log level",
                name,
            )
