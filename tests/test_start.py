import unittest
from unittest.mock import patch

import main
from services import ydb_client


class StartTests(unittest.TestCase):
    @patch("main.send_message")
    @patch("main.clear_state")
    @patch("main.save_user_on_start")
    def test_start_clears_state_sends_menu_and_saves_sender(
        self, save_user, clear_state, send_message
    ):
        main.handle_message({
            "chat": {"id": 100, "type": "private"},
            "from": {"id": 200, "username": "user", "first_name": "Name"},
            "text": "/start referral",
        })

        clear_state.assert_called_once_with(200)
        save_user.assert_called_once_with(200, username="user", first_name="Name")
        send_message.assert_called_once_with(
            100, main.WELCOME_TEXT, reply_markup=main.main_menu_keyboard()
        )

    @patch("main.send_message")
    @patch("main.clear_state")
    @patch("main.save_user_on_start")
    def test_start_without_sender_uses_chat_id(
        self, save_user, clear_state, send_message
    ):
        main.handle_message({"chat": {"id": 100, "type": "private"}, "text": "/start"})

        save_user.assert_called_once_with(100, username="", first_name="")
        send_message.assert_called_once()

    @patch("main.send_message")
    @patch("main.get_state", return_value=("", {}))
    @patch("main.save_user_on_start")
    def test_other_message_does_not_save_user(self, save_user, get_state, send_message):
        main.handle_message({"chat": {"id": 100, "type": "private"}, "text": "hello"})

        save_user.assert_not_called()
        send_message.assert_called_once()

    @patch("services.ydb_client.get_pool", side_effect=RuntimeError("no connection"))
    def test_unavailable_database(self, get_pool):
        ydb_client.save_user_on_start(200)
        ydb_client.clear_state(200)
        self.assertEqual(ydb_client.get_state(200), ("", {}))
        self.assertFalse(ydb_client.set_state(200, "apply:name"))
        with self.assertRaisesRegex(RuntimeError, "no connection"):
            ydb_client.save_lead(200, "name", "contact", "task")


if __name__ == "__main__":
    unittest.main()
