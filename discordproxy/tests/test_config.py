import contextlib
import io
import logging
import unittest
from unittest.mock import patch

from discordproxy import _config, _constants

MODULE_PATH = "discordproxy._config"


@patch(MODULE_PATH + ".logging.config.dictConfig", lambda x: None)
class TestSetupServer(unittest.TestCase):
    def test_should_return_token_when_provided_in_args(self):
        # when
        token, _ = _config.setup_server(["--token", "abc"])
        # then
        self.assertEqual(token, "abc")

    @patch(MODULE_PATH + ".os.environ")
    def test_should_return_token_when_provided_as_environ_var(self, mock_environ):
        # given
        mock_environ.get.return_value = "abc"
        # when
        token, _ = _config.setup_server([])
        # then
        self.assertEqual(token, "abc")

    @patch(MODULE_PATH + ".os.environ", {})
    def test_should_exit_with_error_when_no_token_provided(self):
        # when
        with self.assertRaises(SystemExit) as cm:
            _config.setup_server([])
        # then
        self.assertEqual(cm.exception.code, "ERROR: No Discord bot token provided")

    def test_should_have_all_defaults(self):
        # when
        _, my_args = _config.setup_server(["--token", "abc"])
        # then
        self.assertEqual(my_args.token, "abc")
        self.assertEqual(my_args.host, _constants.DEFAULT_HOST)
        self.assertEqual(my_args.port, _constants.DEFAULT_PORT)
        self.assertEqual(my_args.log_level, "INFO")
        self.assertIsNone(my_args.log_console_level)
        self.assertIsNone(my_args.log_file_level)
        self.assertIsNone(my_args.log_file_path)

    def test_should_not_warn_when_no_deprecated_args_used(self):
        # when
        with self.assertNoLogs(MODULE_PATH):
            _config.setup_server(["--token", "abc"])

    def test_should_warn_when_log_console_level_used(self):
        # when
        with self.assertLogs(MODULE_PATH, level="WARNING") as cm:
            _config.setup_server(["--token", "abc", "--log-console-level", "DEBUG"])
        # then
        self.assertEqual(len(cm.output), 1)
        self.assertIn("--log-console-level", cm.output[0])

    def test_should_warn_when_log_file_level_used(self):
        # when
        with self.assertLogs(MODULE_PATH, level="WARNING") as cm:
            _config.setup_server(["--token", "abc", "--log-file-level", "DEBUG"])
        # then
        self.assertEqual(len(cm.output), 1)
        self.assertIn("--log-file-level", cm.output[0])

    def test_should_warn_when_log_file_path_used(self):
        # when
        with self.assertLogs(MODULE_PATH, level="WARNING") as cm:
            _config.setup_server(["--token", "abc", "--log-file-path", "/tmp"])
        # then
        self.assertEqual(len(cm.output), 1)
        self.assertIn("--log-file-path", cm.output[0])


class TestLoggingConfig(unittest.TestCase):
    def test_should_log_to_stdout_only(self):
        # given
        my_args = _config._parse_args([])
        # when
        config = _config._logging_config(my_args)
        # then
        self.assertEqual(list(config["handlers"]), ["console"])
        handler = config["handlers"]["console"]
        self.assertEqual(handler["stream"], "ext://sys.stdout")
        self.assertEqual(handler["level"], "INFO")
        self.assertEqual(config["loggers"][""]["handlers"], ["console"])
        self.assertEqual(config["loggers"]["discord"]["handlers"], ["console"])

    def test_should_include_timestamp_in_log_format(self):
        # given
        my_args = _config._parse_args([])
        # when
        config = _config._logging_config(my_args)
        # then
        self.assertIn("%(asctime)s", config["formatters"]["console"]["format"])

    def test_should_set_level_from_log_level(self):
        # given
        my_args = _config._parse_args(["--log-level", "DEBUG"])
        # when
        config = _config._logging_config(my_args)
        # then
        self.assertEqual(config["handlers"]["console"]["level"], "DEBUG")

    def test_should_ignore_deprecated_log_console_level(self):
        # given
        my_args = _config._parse_args(["--log-console-level", "ERROR"])
        # when
        config = _config._logging_config(my_args)
        # then
        self.assertEqual(config["handlers"]["console"]["level"], "INFO")

    def test_should_prefer_log_level_over_deprecated_log_console_level(self):
        # given
        my_args = _config._parse_args(
            ["--log-level", "DEBUG", "--log-console-level", "CRITICAL"]
        )
        # when
        config = _config._logging_config(my_args)
        # then
        self.assertEqual(config["handlers"]["console"]["level"], "DEBUG")


class TestSetupServerWithLogging(unittest.TestCase):
    """Runs the real logging setup, which the other tests stub out."""

    def setUp(self):
        loggers = [logging.getLogger(), logging.getLogger("discord")]
        saved = [(lg, lg.handlers[:], lg.level, lg.propagate) for lg in loggers]

        def restore():
            for lg, handlers, level, propagate in saved:
                lg.handlers[:] = handlers
                lg.setLevel(level)
                lg.propagate = propagate

        self.addCleanup(restore)

    def test_should_show_deprecation_warnings_when_old_level_was_critical(self):
        # given
        stdout = io.StringIO()
        # when
        with contextlib.redirect_stdout(stdout):
            _config.setup_server(
                [
                    "--token",
                    "abc",
                    "--log-console-level",
                    "CRITICAL",
                    "--log-file-path",
                    "/tmp",
                ]
            )
        # then
        output = stdout.getvalue()
        self.assertIn("--log-console-level", output)
        self.assertIn("--log-file-path", output)
