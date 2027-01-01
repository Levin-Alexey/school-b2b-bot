import json
import os
import time
import urllib.error
import urllib.request

from handlers import HandlerContext
from handlers import apply as apply_handlers
from handlers import menu as menu_handlers
from services.queue_client import push_lead_to_queue
from services.ydb_client import (
    clear_state,
    get_state,
    get_topic_thread,
    get_user_by_thread,
    save_lead,
    save_topic_thread,
    save_user_on_start,
    set_state,
)

SOURCE = "edu"  # для будущего бота разработки будет "dev"
SUPPORT_GROUP_ID = int(os.environ.get("SUPPORT_GROUP_ID") or "0")
BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
SECRET_TOKEN = os.environ.get("SECRET_TOKEN", "")


# --- Работа с Telegram API (без сторонних библиотек) ---

def tg_request(method: str, payload: dict, retries: int = 2) -> dict | None:
    if not BOT_TOKEN:
        print("ERROR: BOT_TOKEN is empty")
        return None

    if retries < 1:
        raise ValueError("retries must be at least 1")

    url = f"https://api.telegram.org/bot{BOT_TOKEN}/{method}"
    data = json.dumps(payload).encode("utf-8")

    for attempt in range(1, retries + 1):
        req = urllib.request.Request(
            url,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        start = time.time()
        try:
            with urllib.request.urlopen(req, timeout=2) as resp:
                body = resp.read().decode("utf-8")
                print(
                    f"TG OK | {method} | attempt={attempt} | "
                    f"{resp.status} | {time.time() - start:.2f}s"
                )
                return json.loads(body)
        except (urllib.error.URLError, TimeoutError) as e:
            print(
                f"TG ERROR | {method} | attempt={attempt} | "
                f"{type(e).__name__}: {e}"
            )
            if attempt < retries:
                time.sleep(0.3)
        except Exception as e:
            print(f"TG ERROR | {method} | {type(e).__name__}: {e}")
            return None
    return None


def send_message(chat_id: int, text: str, reply_markup: dict | None = None):
    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
    }
    if reply_markup:
        payload["reply_markup"] = reply_markup
    return tg_request("sendMessage", payload)


def edit_message(chat_id: int, message_id: int, text: str, reply_markup: dict | None = None):
    payload = {
        "chat_id": chat_id,
        "message_id": message_id,
        "text": text,
        "parse_mode": "HTML",
    }
    if reply_markup:
        payload["reply_markup"] = reply_markup
    return tg_request("editMessageText", payload)


def delete_message(chat_id: int, message_id: int):
    return tg_request(
        "deleteMessage",
        {"chat_id": chat_id, "message_id": message_id},
    )


def replace_message(
    chat_id: int,
    message_id: int,
    text: str,
    reply_markup: dict | None = None,
):
    """Удалить старое сообщение - отправить новое."""
    delete_result = delete_message(chat_id, message_id)
    if not delete_result or delete_result.get("ok") is not True:
        print("TG ERROR | deleteMessage | could not remove previous menu message")
    return send_message(chat_id, text, reply_markup=reply_markup)


def answer_callback(callback_query_id: str):
    return tg_request("answerCallbackQuery", {"callback_query_id": callback_query_id})


def create_support_topic(user: dict) -> int | None:
    first_name = (user.get("first_name") or "Пользователь").strip()
    username = (user.get("username") or "").strip()
    label = f"[Школа] {first_name}" + (f" (@{username})" if username else "")
    title = label[:120]  # лимит Telegram на название топика — 128 символов

    res = tg_request("createForumTopic", {
        "chat_id": SUPPORT_GROUP_ID,
        "name": title,
    })
    if res and res.get("ok"):
        return res["result"]["message_thread_id"]
    return None


def forward_to_support_topic(user: dict, user_id: int, message_id: int) -> bool:
    if not SUPPORT_GROUP_ID:
        print("ERROR: SUPPORT_GROUP_ID is not set")
        return False

    thread_id = get_topic_thread(SOURCE, user_id)
    if not thread_id:
        thread_id = create_support_topic(user)
        if not thread_id:
            return False
        save_topic_thread(SOURCE, user_id, thread_id)

    res = tg_request("copyMessage", {
        "chat_id": SUPPORT_GROUP_ID,
        "from_chat_id": user_id,
        "message_id": message_id,
        "message_thread_id": thread_id,
    })

    # Если админ вручную удалил топик — создаём новый и повторяем
    if not res or not res.get("ok"):
        new_thread_id = create_support_topic(user)
        if not new_thread_id:
            return False
        save_topic_thread(SOURCE, user_id, new_thread_id)
        res = tg_request("copyMessage", {
            "chat_id": SUPPORT_GROUP_ID,
            "from_chat_id": user_id,
            "message_id": message_id,
            "message_thread_id": new_thread_id,
        })

    return bool(res and res.get("ok"))


# --- Клавиатуры и тексты ---

def main_menu_keyboard() -> dict:
    return {
        "inline_keyboard": [
            [{"text": "🎓 Программы обучения", "callback_data": "menu_program"}],
            [{"text": "🎯 Подобрать обучение для компании", "callback_data": "menu_company"}],
            [{"text": "📊 Кейсы и результаты", "callback_data": "menu_cases"}],
            [{"text": "💼 Формат и стоимость", "callback_data": "menu_formats"}],
            [{"text": "💬 Задать вопрос", "callback_data": "menu_question"}],
            [{"text": "🤖 Внедрение ИИ под ключ", "url": "https://neuronai.pro/"}],
            [{"text": "📄 Правовые документы", "callback_data": "menu_privacy"}],
        ]
    }


def back_to_menu_keyboard() -> dict:
    return {
        "inline_keyboard": [
            [{"text": "📝 Записаться на консультацию", "callback_data": "menu_apply"}],
            [{"text": "⬅️ В главное меню", "callback_data": "menu_main"}],
        ]
    }


WELCOME_TEXT = (
    "<b>Школа ИИ для бизнеса - Neuron_AI</b>\n\n"
    "Обучаем команды и руководителей внедрять нейросети в рабочие процессы: "
    "без воды, на реальных задачах вашей компании.\n\n"
    "Выберите интересующий раздел:"
)


def _handler_context() -> HandlerContext:
    return HandlerContext(
        send_message=send_message,
        edit_message=edit_message,
        replace_message=replace_message,
        welcome_text=WELCOME_TEXT,
        main_menu_keyboard=main_menu_keyboard,
        get_state=get_state,
        set_state=set_state,
        clear_state=clear_state,
        save_lead=save_lead,
        push_lead_to_queue=push_lead_to_queue,
    )


# --- Обработка событий ---

def handle_message(message: dict):
    chat = message.get("chat") or {}
    chat_id = chat.get("id")
    user = message.get("from") or {}

    if not chat_id:
        return

    # Ответ менеджера из группы поддержки
    if SUPPORT_GROUP_ID and chat_id == SUPPORT_GROUP_ID:
        if user.get("is_bot"):
            return
        thread_id = message.get("message_thread_id")
        if not thread_id:
            return  # General
        target_user_id = get_user_by_thread(SOURCE, thread_id)
        if not target_user_id:
            return  # топик другого направления
        tg_request("copyMessage", {
            "chat_id": target_user_id,
            "from_chat_id": SUPPORT_GROUP_ID,
            "message_id": message["message_id"],
        })
        return

    if chat.get("type") != "private":
        return

    text = (message.get("text") or "").strip()
    user_id = user.get("id") or chat_id

    if text.startswith("/start"):
        clear_state(user_id)
        send_message(chat_id, WELCOME_TEXT, reply_markup=main_menu_keyboard())
        save_user_on_start(
            user_id,
            username=user.get("username", ""),
            first_name=user.get("first_name", ""),
        )
        return

    if text and text.split(maxsplit=1)[0].split("@", 1)[0] == "/manager":
        question_text, keyboard = menu_handlers.start_question(user_id, _handler_context())
        send_message(chat_id, question_text, reply_markup=keyboard)
        return

    state, data = get_state(user_id)
    if state in apply_handlers.QUESTIONS:
        apply_handlers.handle_apply_answer(
            _handler_context(), chat_id, user_id, text, state, data
        )
        return

    if state == apply_handlers.CONSENT_STATE:
        send_message(
            chat_id,
            "Чтобы отправить заявку, отметьте согласие и нажмите «Отправить заявку».",
        )
        return

    if state == menu_handlers.SUPPORT_STATE:
        if not forward_to_support_topic(user, user_id, message["message_id"]):
            send_message(
                chat_id,
                "Не удалось передать вопрос. Попробуйте чуть позже.",
                reply_markup=main_menu_keyboard(),
            )
        elif not data.get("notified"):
            data["notified"] = True
            set_state(user_id, menu_handlers.SUPPORT_STATE, data)
            send_message(
                chat_id,
                "Вопрос передан команде - скоро ответим прямо в этом чате.",
                reply_markup=menu_handlers.question_keyboard(),
            )
        return

    send_message(
        chat_id,
        "Выберите нужный раздел в меню ниже:",
        reply_markup=main_menu_keyboard(),
    )


CALLBACK_HANDLERS = {
    "menu_main": menu_handlers.handle_menu_main,
    "menu_program": menu_handlers.handle_menu_program,
    "menu_program_business": menu_handlers.handle_menu_program_business,
    "menu_business_content": menu_handlers.handle_menu_business_content,
    "menu_module_01": menu_handlers.handle_menu_module_01,
    "menu_module_02": menu_handlers.handle_menu_module_02,
    "menu_module_03": menu_handlers.handle_menu_module_03,
    "menu_module_04": menu_handlers.handle_menu_module_04,
    "menu_module_05": menu_handlers.handle_menu_module_05,
    "menu_module_06": menu_handlers.handle_menu_module_06,
    "menu_module_07": menu_handlers.handle_menu_module_07,
    "menu_module_08": menu_handlers.handle_menu_module_08,
    "menu_business_results": menu_handlers.handle_menu_business_results,
    "menu_business_format": menu_handlers.handle_menu_business_format,
    "menu_business_discuss": apply_handlers.handle_menu_apply,
    "menu_program_development": menu_handlers.handle_menu_program_development,
    "menu_development_topics": menu_handlers.handle_menu_development_topics,
    "menu_dev_topic_01": menu_handlers.handle_menu_dev_topic_01,
    "menu_dev_topic_02": menu_handlers.handle_menu_dev_topic_02,
    "menu_dev_topic_03": menu_handlers.handle_menu_dev_topic_03,
    "menu_dev_topic_04": menu_handlers.handle_menu_dev_topic_04,
    "menu_dev_topic_05": menu_handlers.handle_menu_dev_topic_05,
    "menu_dev_topic_06": menu_handlers.handle_menu_dev_topic_06,
    "menu_dev_topic_07": menu_handlers.handle_menu_dev_topic_07,
    "menu_dev_topic_08": menu_handlers.handle_menu_dev_topic_08,
    "menu_dev_topic_09": menu_handlers.handle_menu_dev_topic_09,
    "menu_dev_topic_10": menu_handlers.handle_menu_dev_topic_10,
    "menu_development_results": menu_handlers.handle_menu_development_results,
    "menu_development_format": menu_handlers.handle_menu_development_format,
    "menu_program_choose": menu_handlers.handle_menu_program_choose,
    "menu_company": apply_handlers.handle_menu_apply,
    "menu_cases": menu_handlers.handle_menu_cases,
    "menu_case_leasing": menu_handlers.handle_menu_case_leasing,
    "menu_case_npf": menu_handlers.handle_menu_case_npf,
    "menu_case_logistics": menu_handlers.handle_menu_case_logistics,
    "menu_case_construction": menu_handlers.handle_menu_case_construction,
    "menu_formats": menu_handlers.handle_menu_formats,
    "menu_question": menu_handlers.handle_menu_question,
    "menu_privacy": menu_handlers.handle_menu_privacy,
    "menu_apply": apply_handlers.handle_menu_apply,
    "apply_consent": apply_handlers.handle_consent_toggle,
    "apply_submit": apply_handlers.handle_consent_submit,
}


def handle_callback(callback: dict):
    callback_id = callback.get("id")
    if callback_id:
        answer_callback(callback_id)

    data = callback.get("data", "")
    callback_handler = CALLBACK_HANDLERS.get(data)
    if callback_handler is not None:
        callback_handler(callback, _handler_context())


# --- Точка входа для Yandex Cloud Functions ---

def handler(event, context):
    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    incoming_secret = headers.get("x-telegram-bot-api-secret-token", "")

    if not SECRET_TOKEN or incoming_secret != SECRET_TOKEN:
        print("FORBIDDEN: invalid secret_token")
        return {"statusCode": 403, "body": "Forbidden"}

    body_raw = event.get("body") or "{}"
    try:
        update = json.loads(body_raw) if isinstance(body_raw, str) else body_raw
    except json.JSONDecodeError:
        return {"statusCode": 400, "body": "Bad JSON"}

    if "message" in update:
        handle_message(update["message"])
    elif "callback_query" in update:
        handle_callback(update["callback_query"])

    return {"statusCode": 200, "body": "ok"}
