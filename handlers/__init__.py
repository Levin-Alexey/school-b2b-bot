"""Общие типы для обработчиков бота."""

from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class HandlerContext:
    """Зависимости, которые main передаёт в обработчики."""

    edit_message: Callable[..., object]
    replace_message: Callable[..., object]
    welcome_text: str
    main_menu_keyboard: Callable[[], dict]
