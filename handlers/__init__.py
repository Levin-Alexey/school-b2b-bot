"""Общие типы для обработчиков бота."""

from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class HandlerContext:
    """Зависимости, которые main передаёт в обработчики."""

    send_message: Callable[..., dict | None]
    edit_message: Callable[..., object]
    replace_message: Callable[..., dict | None]
    welcome_text: str
    main_menu_keyboard: Callable[[], dict]
    get_state: Callable[[int], tuple[str, dict]]
    set_state: Callable[..., bool]
    clear_state: Callable[[int], object]
    save_lead: Callable[..., str]
    push_lead_to_queue: Callable[[dict], bool]
