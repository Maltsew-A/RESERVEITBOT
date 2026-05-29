from datetime import datetime, timedelta, time

from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

from core.utils.date_utils import format_date_ru


cancel_button = InlineKeyboardButton(text="❌ Отменить", callback_data="cancel_reservation")


def date_choice_kb(days_ahead: int = 14) -> InlineKeyboardMarkup:

    now = datetime.now()
    today = now.date()

    last_slot_today = time(22, 30)
    start_offset = 1 if now.time() >= last_slot_today else 0

    date_buttons: list[InlineKeyboardButton] = []
    for i in range(start_offset, start_offset + days_ahead):
        d = today + timedelta(days=i)
        date_buttons.append(
            InlineKeyboardButton(text=format_date_ru(d), callback_data=d.strftime("%Y-%m-%d"))
        )

    keyboard: list[list[InlineKeyboardButton]] = [
        date_buttons[i:i + 2] for i in range(0, len(date_buttons), 2)
    ]

    keyboard.append([cancel_button])
    return InlineKeyboardMarkup(inline_keyboard=keyboard)


def people_count_inline_kb(available_counts: list[int]) -> InlineKeyboardMarkup:
    buttons = [
        [InlineKeyboardButton(text=f"До {count} чел.", callback_data=str(count))] for count in available_counts
    ]
    buttons.append([cancel_button])
    buttons.append([InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_date")])

    return InlineKeyboardMarkup(inline_keyboard=buttons)


def time_choice_kb(selected_date: str) -> InlineKeyboardMarkup:
    selected = datetime.strptime(selected_date, "%Y-%m-%d")
    now = datetime.now()
    buttons: list[InlineKeyboardButton] = []

    for hour in range(10, 23):
        for minute in (0, 30):
            t = datetime(year=selected.year, month=selected.month, day=selected.day, hour=hour, minute=minute)
            if selected.date() == now.date() and t <= now:
                continue
            label = t.strftime("%H:%M")
            buttons.append(InlineKeyboardButton(text=label, callback_data=label))

    keyboard = [buttons[i:i + 4] for i in range(0, len(buttons), 4)]
    keyboard.append([cancel_button])
    keyboard.append([InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_people")])
    return InlineKeyboardMarkup(inline_keyboard=keyboard)
