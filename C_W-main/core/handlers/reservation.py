from aiogram import Router, F
from aiogram.types import Message, CallbackQuery
from aiogram.fsm.context import FSMContext

from core.states.user_states import ReservationStates
from core.keyboards.reservation_kb import people_count_inline_kb, date_choice_kb, time_choice_kb
from core.database.database import save_reservation, get_user, cancel_reservation, get_available_seat_options_by_date
from core.keyboards.main_menu_kb import main_menu_kb
from core.utils.date_utils import format_date_ru

import sqlite3
from aiogram import types

router = Router()


@router.message(ReservationStates.waiting_for_name)
async def process_name(message: Message, state: FSMContext):
    await state.update_data(name=message.text)
    await message.answer("Выберите дату бронирования:", reply_markup=date_choice_kb())
    await state.set_state(ReservationStates.waiting_for_date)


@router.callback_query(
    ReservationStates.waiting_for_date,
    (F.data == "cancel_reservation") | (F.data == "back_to_name") | F.data.regexp(r"^\d{4}-\d{2}-\d{2}$")
)
async def process_date_selection(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    selected_date = callback.data

    if selected_date == "cancel_reservation":
        await callback.message.delete()
        await callback.message.answer("❌ Бронирование отменено.", reply_markup=main_menu_kb)
        await state.clear()
        return

    if selected_date == "back_to_name":
        await callback.message.delete()
        await callback.message.answer("Введите ваше имя:")
        await state.set_state(ReservationStates.waiting_for_name)
        return

    available_seats = get_available_seat_options_by_date(date=selected_date)
    if not available_seats:
        await callback.message.edit_text(
            f"❌ К сожалению, на {format_date_ru(selected_date)} нет свободных столов."
        )
        await state.clear()
        return

    await state.update_data(date=selected_date, available_seats=available_seats)

    await callback.message.edit_text(
        "Выберите количество человек:",
        reply_markup=people_count_inline_kb(available_seats)
    )
    await state.set_state(ReservationStates.waiting_for_people_count)


@router.callback_query(
    ReservationStates.waiting_for_people_count,
    (F.data == "cancel_reservation") | (F.data == "back_to_date") | F.data.regexp(r"^\d+$")
)
async def process_people_count(callback: CallbackQuery, state: FSMContext):
    await callback.answer()

    if callback.data == "cancel_reservation":
        await callback.message.delete()
        await callback.message.answer("❌ Бронирование отменено.", reply_markup=main_menu_kb)
        await state.clear()
        return

    if callback.data == "back_to_date":
        await callback.message.delete()
        await callback.message.answer("Выберите дату бронирования:", reply_markup=date_choice_kb())
        await state.set_state(ReservationStates.waiting_for_date)
        return

    people_count = callback.data
    await state.update_data(people_count=people_count)

    data = await state.get_data()
    selected_date = data.get("date")

    if not selected_date:
        await callback.message.answer("⚠️ Сначала выберите дату.")
        return

    await callback.message.edit_text("🕒 Выберите время:", reply_markup=time_choice_kb(selected_date))
    await state.set_state(ReservationStates.waiting_for_time)


@router.callback_query(
    ReservationStates.waiting_for_time,
    (F.data == "cancel_reservation") | (F.data == "back_to_people") | F.data.regexp(r"^\d{2}:\d{2}$")
)
async def process_time_selection(callback: CallbackQuery, state: FSMContext):
    await callback.answer()

    if callback.data == "cancel_reservation":
        await callback.message.delete()
        await callback.message.answer("❌ Бронирование отменено.", reply_markup=main_menu_kb)
        await state.clear()
        return

    if callback.data == "back_to_people":
        data = await state.get_data()
        available_seats = data.get("available_seats") or get_available_seat_options_by_date(data.get("date"))
        if not available_seats:
            await callback.message.answer("⚠️ Не удалось получить список доступных мест.")
            return

        await callback.message.delete()
        await callback.message.answer(
            "Выберите количество человек:",
            reply_markup=people_count_inline_kb(available_seats)
        )
        await state.set_state(ReservationStates.waiting_for_people_count)
        return

    await state.update_data(time=callback.data)
    data = await state.get_data()

    user = get_user(callback.from_user.id)
    if not user:
        await callback.message.answer("❌ Профиль пользователя не найден. Пожалуйста, зарегистрируйтесь.")
        return

    user_id, full_name, phone = user

    reservation_id = data.get("editing_reservation_id")

    if reservation_id:
        new_time = data["time"]

        conn = sqlite3.connect("reservations.db")
        cursor = conn.cursor()

        try:
            cursor.execute("UPDATE reservations SET time = ? WHERE id = ?", (new_time, reservation_id))
            conn.commit()
        except Exception as e:
            conn.rollback()
            print(f"Ошибка при обновлении времени: {e}")
            await callback.message.answer("⚠️ Ошибка при обновлении времени.")
            return
        finally:
            conn.close()

        await callback.message.delete()
        await callback.message.answer(
            "<b>✅ Время бронирования изменено!</b>\n"
            f"🕒 Новое время: {new_time}",
            parse_mode="HTML",
            reply_markup=main_menu_kb
        )
        await state.clear()
        return

    save_reservation(
        user_id=user_id,
        name=full_name,
        people_count=data["people_count"],
        date=data["date"],
        time=data["time"],
        phone=phone
    )

    await callback.message.delete()
    await callback.message.answer(
        "<b>✅ Бронирование успешно!</b>\n"
        f"📌 Имя: {full_name}\n"
        f"👥 Людей: {data['people_count']}\n"
        f"📅 Дата: {format_date_ru(data['date'])}\n"
        f"🕒 Время: {data['time']}\n"
        f"📱 Телефон: {phone}",
        parse_mode="HTML",
        reply_markup=main_menu_kb
    )
    await state.clear()


@router.callback_query(F.data.startswith("edit_"))
async def edit_reservation(callback: CallbackQuery, state: FSMContext):
    reservation_id = int(callback.data.split("_")[1])

    # чтобы "edit_" корректно работал даже если пользователь "застрял" в другом состоянии
    await state.clear()

    conn = sqlite3.connect("reservations.db")
    cursor = conn.cursor()
    cursor.execute("SELECT date, people_count, table_id FROM reservations WHERE id = ?", (reservation_id,))
    result = cursor.fetchone()
    conn.close()

    if not result:
        await callback.answer("Бронирование не найдено.")
        return

    old_date, people_count, table_id = result

    await state.update_data(
        editing_reservation_id=reservation_id,
        date=old_date,
        people_count=people_count,
        table_id=table_id
    )

    await callback.message.edit_text(
        f"📅 Вы выбрали дату: {format_date_ru(old_date)}\n\n🕒 Теперь выберите новое время:",
        reply_markup=time_choice_kb(old_date)
    )
    await state.set_state(ReservationStates.waiting_for_time)
    await callback.answer()


@router.callback_query(F.data.startswith("cancel_"))
async def cancel_reservation_callback(callback: types.CallbackQuery):
    reservation_id = int(callback.data.split("_")[1])
    cancel_reservation(reservation_id)
    await callback.message.edit_text("📅 Ваше бронирование было успешно отменено.")
    await callback.answer()
