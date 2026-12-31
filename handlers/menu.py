"""Обработчики главного меню и подменю программ обучения."""

from handlers import HandlerContext

PROGRAMS_TEXT = (
    "🎓 Программы корпоративного обучения\n\n"
    "Мы помогаем компаниям осваивать искусственный интеллект - от эффективного использования нейросетей в повседневной работе до самостоятельной разработки корпоративных ИИ-решений.\n\n"
    "💼 ИИ для бизнеса и сотрудников\n\n"
    "Практическое обучение работе с нейросетями, повышение эффективности сотрудников и автоматизация повседневных задач. Не требует навыков программирования.\n\n"
    "🚀 Обучение разработке ИИ-решений\n\n"
    "Индивидуальные технические программы под задачи вашей компании: RAG-системы, ИИ-агенты, корпоративные ассистенты, API и автоматизация бизнес-процессов.\n\n"
    "Выберите интересующее вас направление 👇"
)

BUSINESS_TEXT = (
    "💼 ИИ для бизнеса и сотрудников\n\n"
    "Научите вашу команду эффективно использовать искусственный интеллект в ежедневной работе, сокращать время выполнения рутинных задач и повышать качество результатов.\n\n"
    "Наше обучение ориентировано на практику: сотрудники осваивают инструменты ИИ на примерах реальных рабочих задач.\n\n"
    "Кому подходит обучение:\n\n"
    " - Руководителям и собственникам бизнеса\n"
    " - Менеджерам и офисным сотрудникам\n"
    " - Отделам продаж и маркетинга\n"
    " - HR-специалистам\n"
    " - Аналитикам и другим подразделениям\n\n"
    "Особенности обучения:\n\n"
    " - Без навыков программирования\n"
    " - Адаптация под специфику компании\n\n"
    " - Практические задания\n\n"
    " - Работа с реальными бизнес-задачами"
)


SUPPORT_STATE = "support:chat"

QUESTION_TEXT = (
    "<b>Задать вопрос</b>\n\n"
    "Напишите Ваш вопрос - "
    "менеджер ответит прямо здесь. Вопросы обрабатываются в течение одного часа в рабочее время."
)
QUESTION_UNAVAILABLE_TEXT = "Не удалось открыть чат. Попробуйте чуть позже."


def question_keyboard() -> dict:
    return {
        "inline_keyboard": [
            [{"text": "⬅️ В главное меню", "callback_data": "menu_main"}]
        ]
    }


def programs_keyboard() -> dict:
    return {
        "inline_keyboard": [
            [
                {
                    "text": "💼 ИИ для бизнеса и сотрудников",
                    "callback_data": "menu_program_business",
                }
            ],
            [
                {
                    "text": "🚀 Обучение разработке ИИ-решений",
                    "callback_data": "menu_program_development",
                }
            ],
            [
                {
                    "text": "🎯 Помогите мне выбрать программу",
                    "callback_data": "menu_program_choose",
                }
            ],
            [{"text": "🏠 Главное меню", "callback_data": "menu_main"}],
        ]
    }


def business_keyboard() -> dict:
    return {
        "inline_keyboard": [
            [
                {
                    "text": "📚 Содержание программы",
                    "callback_data": "menu_business_content",
                }
            ],
            [
                {
                    "text": "📈 Результаты обучения",
                    "callback_data": "menu_business_results",
                }
            ],
            [
                {
                    "text": "🏢 Формат обучения",
                    "callback_data": "menu_business_format",
                }
            ],
            [
                {
                    "text": "🎯 Обсудить обучение",
                    "callback_data": "menu_business_discuss",
                }
            ],
            [{"text": "Все программы", "callback_data": "menu_program"}],
            [{"text": "🏠 Главное меню", "callback_data": "menu_main"}],
        ]
    }


def _show_callback_message(
    callback: dict,
    context: HandlerContext,
    text: str,
    reply_markup: dict,
    *,
    replace: bool = False,
) -> None:
    message = callback.get("message") or {}
    chat_id = (message.get("chat") or {}).get("id")
    message_id = message.get("message_id")
    if chat_id is None or message_id is None:
        return

    if replace:
        context.replace_message(
            chat_id,
            message_id,
            text,
            reply_markup=reply_markup,
        )
    else:
        context.edit_message(
            chat_id,
            message_id,
            text,
            reply_markup=reply_markup,
        )


def handle_menu_main(callback: dict, context: HandlerContext) -> None:
    """Вернуть пользователя на стартовый экран с главным меню."""
    message = callback.get("message") or {}
    chat_id = (message.get("chat") or {}).get("id")
    user_id = (callback.get("from") or {}).get("id") or chat_id
    if user_id is not None:
        context.clear_state(user_id)

    _show_callback_message(
        callback,
        context,
        context.welcome_text,
        context.main_menu_keyboard(),
        replace=True,
    )


def handle_menu_program(callback: dict, context: HandlerContext) -> None:
    """Показать описание программ и предложить выбрать направление."""
    _show_callback_message(
        callback, context, PROGRAMS_TEXT, programs_keyboard(), replace=True
    )


def handle_menu_program_business(callback: dict, context: HandlerContext) -> None:
    """Показать описание обучения для бизнеса и сотрудников новым сообщением."""
    _show_callback_message(
        callback,
        context,
        BUSINESS_TEXT,
        business_keyboard(),
        replace=True,
    )


def handle_menu_business_content(callback: dict, context: HandlerContext) -> None:
    """Заглушка содержания программы."""
    pass


def handle_menu_business_results(callback: dict, context: HandlerContext) -> None:
    """Заглушка результатов обучения."""
    pass


def handle_menu_business_format(callback: dict, context: HandlerContext) -> None:
    """Заглушка формата обучения."""
    pass


def handle_menu_business_discuss(callback: dict, context: HandlerContext) -> None:
    """Заглушка обсуждения обучения."""
    pass


def handle_menu_program_development(callback: dict, context: HandlerContext) -> None:
    """Заглушка направления «Обучение разработке ИИ-решений»."""
    pass


def handle_menu_program_choose(callback: dict, context: HandlerContext) -> None:
    """Заглушка помощи с выбором программы."""
    pass


def handle_menu_cases(callback: dict, context: HandlerContext) -> None:
    """Кейсы и результаты; callback_data='menu_cases'."""
    pass


def handle_menu_formats(callback: dict, context: HandlerContext) -> None:
    """Формат и стоимость; callback_data='menu_formats'."""
    pass


def handle_menu_question(callback: dict, context: HandlerContext) -> None:
    """Включить чат с менеджером; callback_data='menu_question'."""
    message = callback.get("message") or {}
    chat_id = (message.get("chat") or {}).get("id")
    if chat_id is None:
        return

    user_id = (callback.get("from") or {}).get("id") or chat_id
    saved = context.set_state(user_id, SUPPORT_STATE, {"notified": False})
    _show_callback_message(
        callback,
        context,
        QUESTION_TEXT if saved else QUESTION_UNAVAILABLE_TEXT,
        question_keyboard() if saved else context.main_menu_keyboard(),
        replace=True,
    )


def handle_menu_integration(callback: dict, context: HandlerContext) -> None:
    """Внедрение ИИ под ключ; callback_data='menu_integration'."""
    pass


def handle_menu_privacy(callback: dict, context: HandlerContext) -> None:
    """Правовые документы; callback_data='menu_privacy'."""
    pass
