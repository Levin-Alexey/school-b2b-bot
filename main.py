import json
import os
import time
import urllib.error
import urllib.request

from services.ydb_client import save_user_on_start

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


def answer_callback(callback_query_id: str):
    return tg_request("answerCallbackQuery", {"callback_query_id": callback_query_id})


# --- Клавиатуры и тексты ---

def main_menu_keyboard() -> dict:
    return {
        "inline_keyboard": [
            [{"text": "📚 Программа обучения", "callback_data": "menu_program"}],
            [{"text": "💼 Кейсы и результаты", "callback_data": "menu_cases"}],
            [{"text": "🎯 Форматы и стоимость", "callback_data": "menu_formats"}],
            [{"text": "📝 Записаться на консультацию", "callback_data": "menu_apply"}],
            [{"text": "🤖 Нужно внедрение ИИ под ключ", "callback_data": "menu_integration"}],
            [{"text": "📄 Политика обработки ПДн", "callback_data": "menu_privacy"}],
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
    "<b>Школа ИИ для бизнеса — Neuron_AI</b>\n\n"
    "Обучаем команды и руководителей внедрять нейросети в рабочие процессы: "
    "без воды, на реальных задачах вашей компании.\n\n"
    "Выберите интересующий раздел:"
)


# --- Обработка событий ---

def handle_message(message: dict):
    chat_id = (message.get("chat") or {}).get("id")
    text = (message.get("text") or "").strip()

    if not chat_id:
        return

    if text.startswith("/start"):
        send_message(chat_id, WELCOME_TEXT, reply_markup=main_menu_keyboard())
        user = message.get("from") or {}
        user_id = user.get("id") or chat_id
        save_user_on_start(
            user_id,
            username=user.get("username", ""),
            first_name=user.get("first_name", ""),
        )
    else:
        send_message(
            chat_id,
            "Выберите нужный раздел в меню ниже:",
            reply_markup=main_menu_keyboard(),
        )


def handle_callback(callback: dict):
    callback_id = callback.get("id")
    data = callback.get("data", "")
    message = callback.get("message") or {}
    chat_id = (message.get("chat") or {}).get("id")
    message_id = message.get("message_id")

    if callback_id:
        answer_callback(callback_id)

    if not chat_id or not message_id:
        return

    if data == "menu_main":
        edit_message(chat_id, message_id, WELCOME_TEXT, reply_markup=main_menu_keyboard())
    elif data == "menu_program":
        edit_message(
            chat_id,
            message_id,
            "<b>Программа обучения</b>\n\nРаздел в разработке. Здесь будет описание модулей.",
            reply_markup=back_to_menu_keyboard(),
        )
    elif data == "menu_cases":
        edit_message(
            chat_id,
            message_id,
            "<b>Кейсы и результаты</b>\n\nРаздел в разработке. Здесь будут примеры обученных команд.",
            reply_markup=back_to_menu_keyboard(),
        )
    elif data == "menu_formats":
        edit_message(
            chat_id,
            message_id,
            "<b>Форматы и стоимость</b>\n\nРаздел в разработке. Здесь будут тарифы и форматы.",
            reply_markup=back_to_menu_keyboard(),
        )
    elif data == "menu_apply":
        edit_message(
            chat_id,
            message_id,
            "<b>Запись на консультацию</b>\n\nСкоро здесь появится согласие на обработку ПДн и сбор заявки.",
            reply_markup=back_to_menu_keyboard(),
        )
    elif data == "menu_integration":
        edit_message(
            chat_id,
            message_id,
            "<b>Внедрение ИИ под ключ</b>\n\n"
            "Если нужно не обучение сотрудников, а разработка ИИ-агентов или автоматизации — "
            "переходите в основной раздел компании Neuron_AI.",
            reply_markup=back_to_menu_keyboard(),
        )
    elif data == "menu_privacy":
        edit_message(
            chat_id,
            message_id,
            "<b>Политика обработки ПДн</b>\n\nЗдесь будет ссылка на документ и реквизиты оператора.",
            reply_markup=back_to_menu_keyboard(),
        )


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
