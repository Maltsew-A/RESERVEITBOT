from datetime import datetime
from core.utils.date_utils import format_date_ru
from aiogram import Router, F, types
from aiogram.exceptions import TelegramBadRequest
from aiogram.fsm.context import FSMContext
from aiogram.types import Message
import re

from core.config import load_config
from core.database.database import (
    add_table,
    update_table_status,
    remove_table,
    get_all_tables_with_reservations,
    save_reservation_admin,
    is_banquet_active,
    set_banquet_for_date,
    remove_banquet_for_date,
)
from core.keyboards.admin_kb import (
    number_keyboard,
    seats_keyboard,
    status_keyboard,
    all_tables_admin_keyboard,
    date_selection_keyboard,
)
from core.states.admin_states import AdminTablesState, AddTableState, ChangeStatusState, DeleteTableState
from core.utils.date_utils import format_date_ru

router = Router()

config = load_config()
ADMIN_IDS = [config.admin_id]

dont_have_prem = "У вас нет прав для этой команды"


def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS

def is_valid_ru_phone(phone: str) -> bool:
    """
    Допустимые варианты:
    - 8XXXXXXXXXX
    - +7XXXXXXXXXX

    После удаления всех нецифровых символов должно оставаться 11 цифр,
    первая цифра должна быть 7 или 8.
    """
    normalized = re.sub(r"\D", "", phone)

    if len(normalized) != 11:
        return False

    if normalized[0] not in ("7", "8"):
        return False

    return True

async def _get_selected_date(state: FSMContext) -> str:
    data = await state.get_data()
    return data.get("selected_date") or datetime.now().strftime("%Y-%m-%d")


async def send_tables_list(tables, selected_date: str):
    tables.sort(key=lambda t: t["number"])
    text = f"Список всех столов на {format_date_ru(selected_date)}:\n\n"
    for table in tables:
        text += f"{table['status']}\n"

    banquet_active = is_banquet_active(selected_date)
    reply_markup = all_tables_admin_keyboard(selected_date, banquet_active=banquet_active)
    return text, reply_markup

async def _notify_cancelled_reservations(bot, affected_reservations, reason_text: str):
    for item in affected_reservations:
        user_id = item.get("user_id")
        if not user_id:
            continue

        time_value = item.get("time") or "—"

        try:
            await bot.send_message(
                user_id,
                "⚠️ Ваша бронь была отменена администратором.\n"
                f"Стол: №{item['table_number']}\n"
                f"Дата: {format_date_ru(item['date'])}\n"
                f"Время: {time_value}\n"
                f"Причина: {reason_text}"
            )
        except Exception:
            pass


@router.message(AddTableState.waiting_number)
async def process_table_number(message: Message, state: FSMContext):
    try:
        number = int(message.text)
        if number <= 0:
            raise ValueError

        await state.update_data(number=number)
        await state.set_state(AddTableState.waiting_seats)
        await message.answer(
            f"Вы выбрали стол №{number}.\nТеперь выберите количество мест:",
            reply_markup=seats_keyboard(),
        )
    except ValueError:
        await message.answer("❗ Пожалуйста, введите корректный номер стола (целое число больше 0).")


@router.callback_query(AddTableState.waiting_seats, F.data == "cancel")
async def cancel_add_table(callback: types.CallbackQuery, state: FSMContext):
    selected_date = await _get_selected_date(state)
    await state.set_state(AdminTablesState.viewing_date)
    await state.set_data({"selected_date": selected_date})

    tables = get_all_tables_with_reservations(selected_date)
    text, reply_markup = await send_tables_list(tables, selected_date)
    await callback.message.edit_text(text, reply_markup=reply_markup)
    await callback.answer("Добавление столика отменено.")


@router.callback_query(AddTableState.waiting_seats, F.data.startswith("seats_"))
async def process_table_seats(callback: types.CallbackQuery, state: FSMContext):
    seats = int(callback.data.split("_")[1])
    data = await state.get_data()
    number = data["number"]

    add_table(number, seats)

    selected_date = await _get_selected_date(state)
    await state.set_state(AdminTablesState.viewing_date)
    await state.set_data({"selected_date": selected_date})

    tables = get_all_tables_with_reservations(selected_date)
    text, reply_markup = await send_tables_list(tables, selected_date)
    await callback.message.edit_text(text, reply_markup=reply_markup)
    await callback.answer("Столик добавлен!")


@router.callback_query(F.data == "add_another")
async def add_another_table(callback: types.CallbackQuery, state: FSMContext):
    await state.set_state(AddTableState.waiting_number)
    await callback.message.edit_text("Введите номер нового столика (только цифры):")
    await callback.answer()


@router.callback_query(AddTableState.waiting_seats, F.data == "back_to_number")
async def back_to_number(callback: types.CallbackQuery, state: FSMContext):
    await state.set_state(AddTableState.waiting_number)
    await callback.message.edit_text("Введите номер столика повторно (только цифры):")
    await callback.answer()


@router.message(F.text.lower() == "/all_tables")
async def show_all_tables(message: types.Message, state: FSMContext):
    await state.clear()

    if message.from_user.id not in ADMIN_IDS:
        await message.answer(dont_have_prem)
        return

    await state.set_state(AdminTablesState.choosing_date)
    await message.answer("Выберите дату для просмотра столиков:", reply_markup=date_selection_keyboard())


@router.callback_query(AdminTablesState.choosing_date, F.data.startswith("admin_date_"))
async def admin_choose_date(callback: types.CallbackQuery, state: FSMContext):
    await callback.answer()
    selected_date = callback.data.replace("admin_date_", "", 1)

    await state.set_state(AdminTablesState.viewing_date)
    await state.set_data({"selected_date": selected_date})

    tables = get_all_tables_with_reservations(selected_date)
    text, reply_markup = await send_tables_list(tables, selected_date)
    await callback.message.edit_text(text, reply_markup=reply_markup)


@router.callback_query(F.data == "pick_date")
async def admin_pick_another_date(callback: types.CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer(dont_have_prem, show_alert=True)
        return

    await state.set_state(AdminTablesState.choosing_date)
    await callback.message.edit_text("Выберите дату для просмотра столиков:", reply_markup=date_selection_keyboard())
    await callback.answer()


@router.callback_query(F.data == "change_status")
async def choose_table_for_status(callback: types.CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer(dont_have_prem, show_alert=True)
        return

    selected_date = await _get_selected_date(state)

    await state.set_state(ChangeStatusState.choosing_table)
    await callback.message.edit_text(
        "Выберите номер столика для изменения статуса:",
        reply_markup=number_keyboard(selected_date),
    )
    await callback.answer()


@router.callback_query(F.data == "delete_table")
async def choose_table_for_delete(callback: types.CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer(dont_have_prem, show_alert=True)
        return

    selected_date = await _get_selected_date(state)

    await state.set_state(DeleteTableState.choosing_table)
    await callback.message.edit_text(
        "Выберите номер столика для удаления:",
        reply_markup=number_keyboard(selected_date),
    )
    await callback.answer()


@router.callback_query(ChangeStatusState.choosing_table, F.data.startswith("number_"))
async def choose_status(callback: types.CallbackQuery, state: FSMContext):
    number = int(callback.data.split("_")[1])
    await state.update_data(table_number=number)
    await state.set_state(ChangeStatusState.choosing_new_status)
    await callback.message.edit_text(f"Выберите новый статус для стола №{number}:", reply_markup=status_keyboard())
    await callback.answer()


@router.callback_query(ChangeStatusState.choosing_new_status, F.data.startswith("status_"))
async def apply_new_status(callback: types.CallbackQuery, state: FSMContext):
    status = callback.data.split("_", 1)[1]
    data = await state.get_data()
    number = data["table_number"]

    if status.lower() == "резерв":
        await state.set_state(ChangeStatusState.a_waiting_for_name)
        await callback.message.edit_text(f"Введите имя гостя для брони стола №{number}:")
        await callback.answer()
        return

    selected_date = await _get_selected_date(state)
    data = await state.get_data()
    selected_date = data.get("selected_date")

    affected_reservations = update_table_status(number, status, selected_date)

    await _notify_cancelled_reservations(
        callback.bot,
        affected_reservations,
        f"статус стола №{number} был изменён на «{status}»."
    )

    await state.set_state(AdminTablesState.viewing_date)
    await state.set_data({"selected_date": selected_date})

    tables = get_all_tables_with_reservations(selected_date)
    text, reply_markup = await send_tables_list(tables, selected_date)
    await callback.message.edit_text(text, reply_markup=reply_markup)
    await callback.answer("Статус обновлён!")

@router.message(ChangeStatusState.a_waiting_for_name)
async def admin_enter_guest_name(message: types.Message, state: FSMContext):
    await state.update_data(guest_name=message.text)
    await state.set_state(ChangeStatusState.a_waiting_for_phone)
    await message.answer("Введите номер телефона гостя:")


@router.message(ChangeStatusState.a_waiting_for_phone)
async def admin_enter_guest_phone(message: types.Message, state: FSMContext):
    phone = message.text.strip()

    if not is_valid_ru_phone(phone):
        await message.answer(
            "❌ Некорректный номер телефона.\n"
            "Введите номер в формате 8XXXXXXXXXX или +7XXXXXXXXXX.\n"
            "Допустимо только 11 цифр."
        )
        return

    await state.update_data(guest_phone=phone)
    await state.set_state(ChangeStatusState.a_waiting_for_time)
    await message.answer("Введите время брони (например, 18:30):")


@router.message(ChangeStatusState.a_waiting_for_time)
async def admin_enter_time(message: Message, state: FSMContext):
    time = message.text.strip()

    try:
        datetime.strptime(time, "%H:%M")
    except ValueError:
        await message.answer("❌ Неверный формат времени. Введите время в формате ЧЧ:ММ (например, 18:30).")
        return

    data = await state.get_data()
    name = data["guest_name"]
    phone = data["guest_phone"]
    table_number = data["table_number"]
    selected_date = await _get_selected_date(state)

    reservation_id, affected_reservations = save_reservation_admin(
        name=name,
        phone=phone,
        table_number=table_number,
        time=time,
        date=selected_date,
    )

    await _notify_cancelled_reservations(
        message.bot,
        affected_reservations,
        f"стол №{table_number} был переведён в статус «Резерв»."
    )

    await message.answer(
        f"✅ Стол №{table_number} успешно зарезервирован на {format_date_ru(selected_date)}.\n"
        f"Гость: {name}\n"
        f"Телефон: {phone}\n"
        f"Время: {time}\n"
    )

    await state.set_state(AdminTablesState.viewing_date)
    await state.set_data({"selected_date": selected_date})

    tables = get_all_tables_with_reservations(selected_date)
    text, reply_markup = await send_tables_list(tables, selected_date)
    await message.answer(text, reply_markup=reply_markup)

@router.callback_query(DeleteTableState.choosing_table, F.data.startswith("number_"))
async def delete_table(callback: types.CallbackQuery, state: FSMContext):
    number = int(callback.data.split("_")[1])
    affected_reservations = remove_table(number)

    await _notify_cancelled_reservations(
        callback.bot,
        affected_reservations,
        f"стол №{number} был удалён из системы."
    )

    selected_date = await _get_selected_date(state)
    await state.set_state(AdminTablesState.viewing_date)
    await state.set_data({"selected_date": selected_date})

    tables = get_all_tables_with_reservations(selected_date)
    text, reply_markup = await send_tables_list(tables, selected_date)
    await callback.message.edit_text(text, reply_markup=reply_markup)
    await callback.answer("Столик удалён.")

@router.callback_query(F.data == "add_table")
async def callback_add_table(callback: types.CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer(dont_have_prem, show_alert=True)
        return

    await state.set_state(AddTableState.waiting_number)
    await callback.message.edit_text("Введите номер нового столика (только цифры):")
    await callback.answer()


@router.callback_query(ChangeStatusState.choosing_new_status, F.data == "back_to_number")
async def back_to_table_selection(callback: types.CallbackQuery, state: FSMContext):
    selected_date = await _get_selected_date(state)
    await state.set_state(ChangeStatusState.choosing_table)
    await callback.message.edit_text(
        "Выберите номер столика для изменения статуса:",
        reply_markup=number_keyboard(selected_date),
    )
    await callback.answer()


@router.callback_query(F.data == "back_to_all_tables")
async def back_to_all_tables(callback: types.CallbackQuery, state: FSMContext):
    selected_date = (await state.get_data()).get("selected_date")
    if not selected_date:
        await state.set_state(AdminTablesState.choosing_date)
        await callback.message.edit_text("Выберите дату для просмотра столиков:", reply_markup=date_selection_keyboard())
        await callback.answer()
        return

    await state.set_state(AdminTablesState.viewing_date)
    await state.set_data({"selected_date": selected_date})

    tables = get_all_tables_with_reservations(selected_date)
    text, reply_markup = await send_tables_list(tables, selected_date)
    await callback.message.edit_text(text, reply_markup=reply_markup)
    await callback.answer()


@router.callback_query(F.data.startswith("refresh_tables"))
async def refresh_tables_list(callback: types.CallbackQuery, state: FSMContext):
    if callback.data.startswith("refresh_tables_"):
        selected_date = callback.data.replace("refresh_tables_", "", 1)
        await state.set_state(AdminTablesState.viewing_date)
        await state.set_data({"selected_date": selected_date})
    else:
        selected_date = await _get_selected_date(state)

    tables = get_all_tables_with_reservations(selected_date)
    new_text, new_reply_markup = await send_tables_list(tables, selected_date)

    try:
        await callback.message.edit_text(new_text, reply_markup=new_reply_markup)
        await callback.answer("Список столов обновлён")
    except TelegramBadRequest as e:
        if "message is not modified" in str(e):
            await callback.answer("Нет изменений", show_alert=False)
        else:
            raise e


@router.callback_query(F.data == "banquet_no_date")
async def banquet_no_date(callback: types.CallbackQuery):
    await callback.answer("Сначала выберите дату просмотра.", show_alert=True)


@router.callback_query(F.data.startswith("banquet_off_"))
async def banquet_disable(callback: types.CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer(dont_have_prem, show_alert=True)
        return

    selected_date = callback.data.replace("banquet_off_", "", 1)
    remove_banquet_for_date(selected_date)

    await state.set_state(AdminTablesState.viewing_date)
    await state.set_data({"selected_date": selected_date})

    tables = get_all_tables_with_reservations(selected_date)
    text, reply_markup = await send_tables_list(tables, selected_date)
    await callback.message.edit_text(text, reply_markup=reply_markup)
    await callback.answer("Банкет снят.")


@router.callback_query(F.data.startswith("banquet_"))
async def banquet_enable(callback: types.CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer(dont_have_prem, show_alert=True)
        return

    # ВАЖНО: не перехватывать другие callback'и
    if callback.data.startswith("banquet_off_") or callback.data == "banquet_no_date":
        await callback.answer()
        return

    selected_date = callback.data.replace("banquet_", "", 1)

    # Включаем банкет: отменяем все брони на дату и получаем список пользователей для уведомления
    affected_user_ids = set_banquet_for_date(selected_date)

    # Рассылка пользователям, чьи брони были отменены
    notified_count = 0
    for user_id in set(affected_user_ids):
        try:
            await callback.bot.send_message(
                user_id,
                "⚠️ Ваша бронь была отменена администратором.\n"
                f"Дата: {format_date_ru(selected_date)}\n"
                "В ресторане запланирован банкет на этот день.\n"
                "Пожалуйста, выберите другую дату для бронирования."
            )
            notified_count += 1
        except Exception:
            # Пользователь мог заблокировать бота / недоступен
            pass

    await state.set_state(AdminTablesState.viewing_date)
    await state.set_data({"selected_date": selected_date})

    tables = get_all_tables_with_reservations(selected_date)
    text, reply_markup = await send_tables_list(tables, selected_date)
    await callback.message.edit_text(text, reply_markup=reply_markup)

    if affected_user_ids:
        await callback.answer(f"Банкет включён. Отменено броней: {len(set(affected_user_ids))}", show_alert=False)
    else:
        await callback.answer("Банкет включён: все столы заняты на эту дату.", show_alert=False)