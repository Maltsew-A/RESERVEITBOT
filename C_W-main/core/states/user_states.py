from aiogram.fsm.state import StatesGroup, State


class ReservationStates(StatesGroup):
    waiting_for_name = State()  # Ожидаем имя
    waiting_for_date = State()  # Ожидаем дату
    waiting_for_people_count = State()  # Ожидаем количество человек
    waiting_for_time = State()  # Ожидаем время
    waiting_for_phone = State()  # Ожидаем телефон
