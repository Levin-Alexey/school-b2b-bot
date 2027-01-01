import unittest
from unittest.mock import patch

import main
from handlers import menu

GROUP_ID = -100500


@patch.object(main, "SUPPORT_GROUP_ID", GROUP_ID)
@patch("main.tg_request", return_value={"ok": True})
class SupportChatTests(unittest.TestCase):
    def private_message(self):
        main.handle_message({
            "message_id": 5,
            "chat": {"id": 200, "type": "private"},
            "from": {"id": 200},
            "text": "Вопрос",
        })

    def group_message(self, **extra):
        main.handle_message({
            "message_id": 9,
            "chat": {"id": GROUP_ID, "type": "supergroup"},
            "from": {"id": 1},
            **extra,
        })

    @patch("main.set_state", return_value=True)
    def test_button_opens_chat(self, set_state, request):
        main.handle_callback({
            "data": "menu_question",
            "from": {"id": 200},
            "message": {"chat": {"id": 200}, "message_id": 7},
        })

        set_state.assert_called_once_with(200, menu.SUPPORT_STATE, {"notified": False})
        self.assertEqual(request.call_args.args[1]["text"], menu.QUESTION_TEXT)

    @patch("main.get_state", return_value=(menu.SUPPORT_STATE, {"notified": False}))
    @patch("main.forward_to_support_topic", return_value=True)
    @patch("main.set_state", return_value=True)
    def test_manager_command_opens_chat_and_forwards_question(
        self, set_state, forward, get_state, request
    ):
        main.handle_message({
            "message_id": 4,
            "chat": {"id": 200, "type": "private"},
            "from": {"id": 200},
            "text": "/manager",
        })
        set_state.assert_called_once_with(200, menu.SUPPORT_STATE, {"notified": False})
        self.assertEqual(request.call_args.args[1]["text"], menu.QUESTION_TEXT)
        self.assertEqual(request.call_args.args[1]["reply_markup"], menu.question_keyboard())
        forward.assert_not_called()
        self.private_message()
        forward.assert_called_once_with({"id": 200}, 200, 5)

    @patch("main.get_state")
    @patch("main.set_state", return_value=False)
    def test_manager_command_reports_state_failure(self, set_state, get_state, request):
        main.handle_message({
            "chat": {"id": 200, "type": "private"},
            "from": {"id": 200},
            "text": "/manager",
        })
        self.assertEqual(request.call_args.args[1]["text"], menu.QUESTION_UNAVAILABLE_TEXT)
        get_state.assert_not_called()

    @patch("main.set_state")
    @patch("main.get_topic_thread", return_value=33)
    def test_question_is_forwarded_and_acknowledged_once(
        self, get_topic, set_state, request
    ):
        for notified, methods in (
            (False, ["copyMessage", "sendMessage"]),
            (True, ["copyMessage"]),
        ):
            with self.subTest(notified=notified):
                request.reset_mock()
                with patch(
                    "main.get_state",
                    return_value=(menu.SUPPORT_STATE, {"notified": notified}),
                ):
                    self.private_message()

                self.assertEqual([c.args[0] for c in request.call_args_list], methods)
                self.assertEqual(
                    request.call_args_list[0].args[1]["message_thread_id"], 33
                )

    @patch("main.get_user_by_thread", return_value=200)
    def test_manager_reply_reaches_user(self, get_user, request):
        self.group_message(message_thread_id=33)

        get_user.assert_called_once_with("edu", 33)
        request.assert_called_once_with("copyMessage", {
            "chat_id": 200,
            "from_chat_id": GROUP_ID,
            "message_id": 9,
        })

    def test_other_group_messages_are_ignored(self, request):
        self.group_message()
        self.group_message(message_thread_id=33, **{"from": {"is_bot": True}})
        main.handle_message({"chat": {"id": -1, "type": "group"}, "text": "/start"})

        request.assert_not_called()


if __name__ == "__main__":
    unittest.main()
