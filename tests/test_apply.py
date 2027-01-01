import itertools
import json
import unittest
from unittest.mock import MagicMock, patch

import main
from handlers import apply
from services import queue_client


class ApplyFlowTests(unittest.TestCase):
    def setUp(self):
        self.states = {}
        self.calls = []
        message_ids = itertools.count(100)

        def tg_request(method, payload):
            self.calls.append((method, payload))
            return {"ok": True, "result": {"message_id": next(message_ids)}}

        def set_state(user_id, state, data=None):
            self.states[user_id] = (state, json.loads(json.dumps(data)))
            return True

        self.save_lead = MagicMock(return_value="lead-1")
        self.push = MagicMock(return_value=True)
        patcher = patch.multiple(
            main,
            tg_request=tg_request,
            set_state=set_state,
            get_state=lambda user_id: self.states.get(user_id, ("", {})),
            clear_state=lambda user_id: self.states.pop(user_id, None),
            save_lead=self.save_lead,
            push_lead_to_queue=self.push,
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def press(self, data, message_id=7):
        main.handle_callback({
            "data": data,
            "from": {"id": 200},
            "message": {"chat": {"id": 100}, "message_id": message_id},
        })

    def answer(self, text):
        self.calls.clear()
        main.handle_message({
            "chat": {"id": 100, "type": "private"},
            "from": {"id": 200},
            "text": text,
        })

    def sent_text(self):
        return self.calls[-1][1]["text"]

    def test_three_answers_create_and_queue_lead(self):
        self.press("menu_company")
        self.assertEqual(self.sent_text(), apply.QUESTIONS[apply.NAME_STATE])

        for text, state in (("Иван", apply.CONTACT_STATE), ("@ivan", apply.TASK_STATE)):
            prompt_id = self.states[200][1]["prompt_id"]
            self.answer(text)
            self.assertEqual(self.calls[0][0], "deleteMessage")
            self.assertEqual(self.calls[0][1]["message_id"], prompt_id)
            self.assertEqual(self.sent_text(), apply.QUESTIONS[state])

        self.answer("Обучить отдел продаж")
        self.assertEqual(self.states[200][0], apply.CONSENT_STATE)
        self.assertIn('href="https://b2bai.neuronai.pro/politika-obrabotki-personalnyh-dannyh-telegram/"', self.sent_text())
        self.assertIn('href="https://b2bai.neuronai.pro/soglasie-na-obrabotku-personalnyh-dannyh-telegram/"', self.sent_text())
        self.save_lead.assert_not_called()
        self.push.assert_not_called()
        prompt_id = self.states[200][1]["prompt_id"]
        self.press("apply_submit", prompt_id)
        self.save_lead.assert_not_called()
        self.press("apply_consent", prompt_id)
        self.assertTrue(self.states[200][1]["consent"])
        self.assertIn("☑️", self.calls[-1][1]["reply_markup"]["inline_keyboard"][0][0]["text"])
        self.press("apply_submit", prompt_id)

        self.save_lead.assert_called_once_with(
            200, "Иван", "@ivan", "Обучить отдел продаж", status="queued"
        )
        self.push.assert_called_once_with({
            "id": "lead-1",
            "name": "Иван",
            "contact": "@ivan",
            "description": "Обучить отдел продаж",
            "source": "tg-bot-edu",
        })
        self.assertEqual(self.sent_text(), apply.SUCCESS_TEXT)
        self.assertEqual(self.states, {})
        self.press("apply_submit", prompt_id)
        self.save_lead.assert_called_once()

    def test_revoked_consent_and_stale_buttons_cannot_submit(self):
        self.states[200] = (apply.CONSENT_STATE, {
            "prompt_id": 5, "name": "Иван", "contact": "@ivan",
            "description": "задача", "consent": False,
        })
        self.press("apply_consent", 6)
        self.press("apply_submit", 6)
        self.assertFalse(self.states[200][1]["consent"])
        self.press("apply_consent", 5)
        self.press("apply_consent", 5)
        self.press("apply_submit", 5)
        self.save_lead.assert_not_called()
        self.push.assert_not_called()

    def test_consent_state_write_failure_does_not_allow_submit(self):
        self.states[200] = (apply.CONSENT_STATE, {
            "prompt_id": 5, "name": "Иван", "contact": "@ivan",
            "description": "задача", "consent": False,
        })
        with patch.object(main, "set_state", return_value=False):
            self.press("apply_consent", 5)
        self.assertIn("Не удалось", self.sent_text())
        self.press("apply_submit", 5)
        self.save_lead.assert_not_called()

    def test_all_entry_points_require_consent_and_can_cancel(self):
        for entry in ("menu_company", "menu_apply", "menu_business_discuss"):
            with self.subTest(entry=entry):
                self.press(entry)
                self.answer("Иван")
                self.answer("@ivan")
                self.answer("задача")
                self.assertEqual(self.states[200][0], apply.CONSENT_STATE)
                prompt_id = self.states[200][1]["prompt_id"]
                self.press("menu_main", prompt_id)
                self.press("apply_consent", prompt_id)
                self.press("apply_submit", prompt_id)
                self.assertEqual(self.states, {})
                self.save_lead.assert_not_called()
                self.push.assert_not_called()

    def test_cancel_stops_form(self):
        self.press("menu_apply")
        self.press("menu_main")
        self.answer("Иван")

        self.assertEqual(self.states, {})
        self.save_lead.assert_not_called()

    def test_non_text_answer_repeats_question(self):
        self.press("menu_company")
        self.answer("")

        self.assertEqual(self.states[200][0], apply.NAME_STATE)
        self.assertIn(apply.TEXT_REQUIRED_NOTICE, self.sent_text())

    def test_save_and_queue_failures(self):
        for save_error, expected in (
            (RuntimeError("db"), apply.SAVE_FAILED_TEXT),
            (None, apply.DELAYED_TEXT),
        ):
            with self.subTest(expected=expected):
                self.save_lead.side_effect = save_error
                self.push.return_value = False
                self.states[200] = (apply.CONSENT_STATE, {
                    "prompt_id": 5, "name": "Иван", "contact": "@ivan",
                    "description": "задача", "consent": True,
                })
                self.press("apply_submit", 5)

                self.assertEqual(self.sent_text(), expected)
                self.assertEqual(self.states, {})

    def test_failed_state_save_is_reported(self):
        with patch.object(main, "set_state", return_value=False):
            self.press("menu_company")

        self.assertEqual(self.sent_text(), apply.UNAVAILABLE_TEXT)


class QueueClientTests(unittest.TestCase):
    @patch.object(queue_client, "YMQ_QUEUE_URL", "queue-url")
    @patch.object(queue_client, "_get_client")
    def test_push_returns_result(self, get_client):
        send = get_client.return_value.send_message
        self.assertTrue(queue_client.push_lead_to_queue({"name": "Иван"}))
        self.assertEqual(json.loads(send.call_args.kwargs["MessageBody"]), {"name": "Иван"})

        send.side_effect = RuntimeError("offline")
        self.assertFalse(queue_client.push_lead_to_queue({}))


if __name__ == "__main__":
    unittest.main()
