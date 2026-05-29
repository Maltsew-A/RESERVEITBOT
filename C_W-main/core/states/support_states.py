from aiogram.fsm.state import State, StatesGroup


class SupportState(StatesGroup):
    waiting_for_admin_message = State()
    waiting_for_user_message = State()
