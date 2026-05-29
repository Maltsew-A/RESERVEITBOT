from aiogram.fsm.state import StatesGroup, State


class AdminTablesState(StatesGroup):
    choosing_date = State()
    viewing_date = State()


class AddTableState(StatesGroup):
    waiting_number = State()
    waiting_seats = State()


class ChangeStatusState(StatesGroup):
    choosing_table = State()
    choosing_new_status = State()
    a_waiting_for_name = State()
    a_waiting_for_time = State()
    a_waiting_for_phone = State()


class DeleteTableState(StatesGroup):
    choosing_table = State()
