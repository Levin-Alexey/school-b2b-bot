"""Заявка на консультацию из трёх вопросов."""

from handlers import HandlerContext

NAME_STATE = "apply:name"
CONTACT_STATE = "apply:contact"
TASK_STATE = "apply:task"

QUESTIONS = {
    NAME_STATE: "<b>Запись на консультацию (шаг 1 из 3)</b>\n\nКак Вас зовут?",
    CONTACT_STATE: (
        "<b>Шаг 2 из 3</b>\n\n"
        "Укажите контакт для связи (телефон, @telegram или email):"
    ),
    TASK_STATE: (
        "<b>Шаг 3 из 3</b>\n\n"
        "Коротко опишите задачу обучения(какой отдел или что необходимо изучить):"
    ),
}

TEXT_REQUIRED_NOTICE = "Пожалуйста, ответьте текстовым сообщением.\n\n"
UNAVAILABLE_TEXT = "Не удалось начать заявку. Попробуйте ещё раз чуть позже."
SAVE_FAILED_TEXT = "Не удалось сохранить заявку. Попробуйте ещё раз чуть позже."
SUCCESS_TEXT = "Спасибо! Заявка принята - свяжемся с Вами в течение часа в рабочее время."
DELAYED_TEXT = (
    "Заявка сохранена, но передача в CRM временно задержана. "
    "Мы всё равно её обработаем."
)


def cancel_keyboard() -> dict:
    return {"inline_keyboard": [[{"text": "⬅️ Отмена", "callback_data": "menu_main"}]]}


def _show(
    context: HandlerContext,
    chat_id: int,
    old_message_id: int | None,
    text: str,
    reply_markup: dict,
):
    if old_message_id is None:
        return context.send_message(chat_id, text, reply_markup=reply_markup)
    return context.replace_message(
        chat_id, old_message_id, text, reply_markup=reply_markup
    )


def _ask(
    context: HandlerContext,
    chat_id: int,
    user_id: int,
    state: str,
    data: dict,
    old_message_id: int | None,
    notice: str = "",
) -> None:
    """Заменить предыдущий вопрос новым и запомнить шаг."""
    result = _show(
        context, chat_id, old_message_id, notice + QUESTIONS[state], cancel_keyboard()
    )
    # Шаг не меняем, если пользователь не увидел вопрос.
    if not result or result.get("ok") is not True:
        return

    prompt_id = result["result"]["message_id"]
    if not context.set_state(user_id, state, {**data, "prompt_id": prompt_id}):
        _show(
            context, chat_id, prompt_id, UNAVAILABLE_TEXT, context.main_menu_keyboard()
        )


def handle_menu_apply(callback: dict, context: HandlerContext) -> None:
    """Начать заявку; callback_data='menu_company', 'menu_apply' или 'menu_business_discuss'."""
    message = callback.get("message") or {}
    chat_id = (message.get("chat") or {}).get("id")
    message_id = message.get("message_id")
    if chat_id is None or message_id is None:
        return

    user_id = (callback.get("from") or {}).get("id") or chat_id
    _ask(context, chat_id, user_id, NAME_STATE, {}, message_id)


def handle_apply_answer(
    context: HandlerContext,
    chat_id: int,
    user_id: int,
    text: str,
    state: str,
    data: dict,
) -> None:
    """Принять ответ на текущий вопрос анкеты."""
    prompt_id = data.get("prompt_id")

    if not text:
        _ask(context, chat_id, user_id, state, data, prompt_id, TEXT_REQUIRED_NOTICE)
        return

    if state == NAME_STATE:
        data["name"] = text
        _ask(context, chat_id, user_id, CONTACT_STATE, data, prompt_id)
        return

    if state == CONTACT_STATE:
        data["contact"] = text
        _ask(context, chat_id, user_id, TASK_STATE, data, prompt_id)
        return

    name = data.get("name", "")
    contact = data.get("contact", "")

    try:
        lead_id = context.save_lead(user_id, name, contact, text, status="queued")
    except Exception:
        context.clear_state(user_id)
        _show(
            context, chat_id, prompt_id, SAVE_FAILED_TEXT, context.main_menu_keyboard()
        )
        return

    queued = context.push_lead_to_queue(
        {
            "id": lead_id,
            "name": name,
            "contact": contact,
            "description": text,
            "source": "tg-bot-edu",
        }
    )
    context.clear_state(user_id)
    _show(
        context,
        chat_id,
        prompt_id,
        SUCCESS_TEXT if queued else DELAYED_TEXT,
        context.main_menu_keyboard(),
    )
