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
    @patch("main.clear_state")
    @patch("main.tg_request", return_value={"ok": True})
    def test_menu_navigation_replaces_messages(self, request, clear_state):
        screens = (
            ("menu_program", menu.PROGRAMS_TEXT, menu.programs_keyboard()),
            ("menu_program_business", menu.BUSINESS_TEXT, menu.business_keyboard()),
            ("menu_program", menu.PROGRAMS_TEXT, menu.programs_keyboard()),
            ("menu_main", main.WELCOME_TEXT, main.main_menu_keyboard()),
        )
        for message_id, (data, text, keyboard) in enumerate(screens, start=7):
            with self.subTest(data=data, message_id=message_id):
                request.reset_mock()
                main.handle_callback({
                    "id": "callback",
                    "data": data,
                    "message": {"chat": {"id": 42}, "message_id": message_id},
                })

                self.assertEqual(
                    [call.args[0] for call in request.call_args_list],
                    ["answerCallbackQuery", "deleteMessage", "sendMessage"],
                )
                self.assertEqual(
                    request.call_args_list[1].args[1],
                    {"chat_id": 42, "message_id": message_id},
                )
                self.assertEqual(request.call_args_list[2].args[1], {
                    "chat_id": 42,
                    "text": text,
                    "parse_mode": "HTML",
                    "reply_markup": keyboard,
                })

    @patch("main.tg_request", side_effect=[{"ok": True}, None, {"ok": True}])
    def test_failed_delete_still_sends_new_message(self, request):
        main.handle_callback({
            "id": "callback",
            "data": "menu_program_business",
            "message": {"chat": {"id": 42}, "message_id": 7},
        })

        self.assertEqual(
            [call.args[0] for call in request.call_args_list],
            ["answerCallbackQuery", "deleteMessage", "sendMessage"],
        )


if __name__ == "__main__":
    unittest.main()
