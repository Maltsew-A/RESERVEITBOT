from aiogram.types import ReplyKeyboardMarkup, KeyboardButton

main_menu_kb = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="📋 Личный кабинет")],
        [KeyboardButton(text="🍽 Забронировать столик")],
        [KeyboardButton(text="📅 Открыть список бронирований")],
        [KeyboardButton(text="💬 Чат с администратором")],
        [KeyboardButton(text="🔐 Политика обработки данных")],
    ],
    resize_keyboard=True
)