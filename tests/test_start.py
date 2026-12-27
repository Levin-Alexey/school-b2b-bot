import unittest
from unittest.mock import patch

import main
from services import ydb_client


class StartTests(unittest.TestCase):
    @patch("main.send_message")
    @patch("main.save_user_on_start")
    def test_start_saves_sender_before_sending_menu(self, save_user, send_message):
        message = {
            "chat": {"id": 100},
            "from": {"id": 200, "username": "user", "first_name": "Name"},
            "text": "/start referral",
        }

        def check_saved(*args, **kwargs):
            save_user.assert_called_once_with(200, username="user", first_name="Name")

        send_message.side_effect = check_saved
        main.handle_message(message)
        send_message.assert_called_once_with(
            100, main.WELCOME_TEXT, reply_markup=main.main_menu_keyboard()
        )

    @patch("main.send_message")
    @patch("main.save_user_on_start")
    def test_start_without_sender_uses_chat_id(self, save_user, send_message):
        main.handle_message({"chat": {"id": 100}, "text": "/start"})

        save_user.assert_called_once_with(100, username="", first_name="")
        send_message.assert_called_once()

    @patch("main.send_message")
    @patch("main.save_user_on_start")
    def test_other_message_does_not_save_user(self, save_user, send_message):
        main.handle_message({"chat": {"id": 100}, "text": "hello"})

        save_user.assert_not_called()
        send_message.assert_called_once()

    @patch("main.send_message")
    @patch("main.save_user_on_start", side_effect=RuntimeError("database failed"))
    def test_save_failure_is_not_acknowledged(self, save_user, send_message):
        with self.assertRaisesRegex(RuntimeError, "database failed"):
            main.handle_message({"chat": {"id": 100}, "text": "/start"})
        send_message.assert_not_called()

    @patch("services.ydb_client.get_pool")
    def test_ydb_write_failure_is_propagated(self, get_pool):
        get_pool.return_value.retry_operation_sync.side_effect = RuntimeError("write failed")

        with self.assertRaisesRegex(RuntimeError, "write failed"):
            ydb_client.save_user_on_start(200)


if __name__ == "__main__":
    unittest.main()
