import unittest
import urllib.error
from unittest.mock import MagicMock, patch

import main
from handlers import menu


class TelegramRequestTests(unittest.TestCase):
    @patch.object(main, "BOT_TOKEN", "test-token")
    @patch("main.time.sleep")
    @patch("main.urllib.request.urlopen")
    def test_timeout_then_success(self, urlopen, sleep):
        response = MagicMock()
        response.status = 200
        response.read.return_value = b'{"ok": true}'
        urlopen.side_effect = [TimeoutError("timeout"), response]
        response.__enter__.return_value = response

        self.assertEqual(main.tg_request("sendMessage", {}), {"ok": True})
        self.assertEqual(urlopen.call_count, 2)
        self.assertEqual(urlopen.call_args.kwargs["timeout"], 2)
        sleep.assert_called_once_with(0.3)

    @patch.object(main, "BOT_TOKEN", "test-token")
    @patch("main.time.sleep")
    @patch("main.urllib.request.urlopen", side_effect=urllib.error.URLError("offline"))
    def test_exhausted_retries(self, urlopen, sleep):
        self.assertIsNone(main.tg_request("sendMessage", {}, retries=3))
        self.assertEqual(urlopen.call_count, 3)
        self.assertEqual(sleep.call_count, 2)

    @patch.object(main, "BOT_TOKEN", "test-token")
    @patch("main.time.sleep")
    @patch("main.urllib.request.urlopen", side_effect=ValueError("invalid"))
    def test_other_errors_are_not_retried(self, urlopen, sleep):
        self.assertIsNone(main.tg_request("sendMessage", {}))
        urlopen.assert_called_once()
        sleep.assert_not_called()

    @patch.object(main, "BOT_TOKEN", "test-token")
    def test_retries_must_be_positive(self):
        with self.assertRaises(ValueError):
            main.tg_request("sendMessage", {}, retries=0)


class MenuTransitionTests(unittest.TestCase):
    @patch("main.tg_request", return_value={"ok": True})
    def test_program_menu_replaces_message(self, request):
        main.handle_callback({
            "id": "callback",
            "data": "menu_program",
            "message": {"chat": {"id": 42}, "message_id": 7},
        })

        self.assertEqual(
            [call.args[0] for call in request.call_args_list],
            ["answerCallbackQuery", "deleteMessage", "sendMessage"],
        )
        self.assertEqual(request.call_args_list[1].args[1], {"chat_id": 42, "message_id": 7})
        self.assertEqual(request.call_args_list[2].args[1], {
            "chat_id": 42,
            "text": menu.PROGRAMS_TEXT,
            "parse_mode": "HTML",
            "reply_markup": menu.programs_keyboard(),
        })


if __name__ == "__main__":
    unittest.main()
