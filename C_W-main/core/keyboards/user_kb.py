from aiogram.types import (
    ReplyKeyboardMarkup,
    KeyboardButton,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
)

from core.config import POLICY_URL


def contact_request_kb():
    contact_button = KeyboardButton(
        text="📞 Отправить номер телефона",
        request_contact=True
    )
    return ReplyKeyboardMarkup(
        keyboard=[[contact_button]],
        resize_keyboard=True,
        one_time_keyboard=False
    )


def privacy_policy_inline_kb():
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📄 Открыть политику", url=POLICY_URL)]
        ]
    )


def edit_profile_inline_kb():
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✏️ Изменить данные", callback_data="edit_profile")]
        ]
    )