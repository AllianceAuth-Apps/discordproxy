import unittest
from pathlib import Path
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
        self.assertEqual(my_args.log_file_level, "INFO")
        self.assertEqual(my_args.log_console_level, "CRITICAL")
        self.assertIsNone(my_args.log_file_path)

    def test_should_set_log_file_path_to_cwd(self):
        # given
        my_args = _config._parse_args([])
        # when
        logger_dict = _config._logging_config(my_args)
        # then
        self.assertEqual(
            logger_dict["handlers"]["file"]["filename"],
            str(Path.cwd() / _config._LOG_FILE_NAME),
        )

    def test_should_set_log_file_path_to_given_path(self):
        # given
        my_path = Path(__file__).parent
        my_args = _config._parse_args(["--log-file-path", str(my_path)])
        # when
        logger_dict = _config._logging_config(my_args)
        # then
        self.assertEqual(
            logger_dict["handlers"]["file"]["filename"],
            str(my_path / _config._LOG_FILE_NAME),
        )
