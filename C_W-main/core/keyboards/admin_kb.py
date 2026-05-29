from __future__ import annotations

from datetime import datetime, timedelta

from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

from core.database.database import get_all_tables_with_reservations
from core.utils.date_utils import format_date_ru


def number_keyboard(selected_date: str) -> InlineKeyboardMarkup:
    """Keyboard with existing table numbers for a given date."""
    tables = get_all_tables_with_reservations(selected_date)
    tables = sorted(tables, key=lambda table: table["number"])

    buttons: list[list[InlineKeyboardButton]] = []
    row: list[InlineKeyboardButton] = []

    for table in tables:
        number = table["number"]
        row.append(InlineKeyboardButton(text=f"Стол #{number}", callback_data=f"number_{number}"))

        if len(row) == 2:
            buttons.append(row)
            row = []

    if row:
        buttons.append(row)

    buttons.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="back_to_all_tables")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def seats_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="2 места", callback_data="seats_2"),
                InlineKeyboardButton(text="4 места", callback_data="seats_4"),
                InlineKeyboardButton(text="8 мест", callback_data="seats_8"),
            ],
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="back_to_number")],
        ]
    )


def status_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🔴 Занят", callback_data="status_Занят")],
            [InlineKeyboardButton(text="🟠 Резерв", callback_data="status_Резерв")],
            [InlineKeyboardButton(text="🟢 Свободен", callback_data="status_Свободен")],
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="back_to_number")],
        ]
    )


def all_tables_admin_keyboard(selected_date: str | None = None, banquet_active: bool = False) -> InlineKeyboardMarkup:
    refresh_cb = f"refresh_tables_{selected_date}" if selected_date else "refresh_tables"

    if selected_date and not banquet_active:
        banquet_btn = InlineKeyboardButton(text="🎉 Банкет", callback_data=f"banquet_{selected_date}")
    elif selected_date and banquet_active:
        banquet_btn = InlineKeyboardButton(text="🧹 Снять банкет", callback_data=f"banquet_off_{selected_date}")
    else:
        banquet_btn = InlineKeyboardButton(text="🎉 Банкет", callback_data="banquet_no_date")

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✏️ Изменить статус", callback_data="change_status"),
                InlineKeyboardButton(text="🗑️ Удалить столик", callback_data="delete_table"),
            ],
            [InlineKeyboardButton(text="➕ Добавить столик", callback_data="add_table")],
            [banquet_btn],
            [InlineKeyboardButton(text="🔄 Обновить", callback_data=refresh_cb)],
            [InlineKeyboardButton(text="📅 Выбрать другую дату", callback_data="pick_date")],
        ]
    )


def date_selection_keyboard(days_ahead: int = 14) -> InlineKeyboardMarkup:
    """Admin date picker for the next `days_ahead` days.

    callback_data: admin_date_YYYY-MM-DD
    """
    today = datetime.now().date()

    buttons: list[InlineKeyboardButton] = []
    for i in range(days_ahead):
        d = today + timedelta(days=i)
        buttons.append(
            InlineKeyboardButton(
                text=format_date_ru(d),
                callback_data=f"admin_date_{d.strftime('%Y-%m-%d')}"
            )
        )

    keyboard = [buttons[i:i + 2] for i in range(0, len(buttons), 2)]
    keyboard.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="back_to_all_tables")])
    return InlineKeyboardMarkup(inline_keyboard=keyboard)
