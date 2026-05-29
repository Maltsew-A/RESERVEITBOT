from datetime import datetime

from aiogram import Router, types, F
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State
from aiogram.types import ReplyKeyboardRemove, InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.filters import CommandStart, Command

from core.config import POLICY_URL, POLICY_VERSION
from core.database.database import add_user, get_user, get_available_seat_options, get_user_reservations
from core.keyboards.main_menu_kb import main_menu_kb
from core.keyboards.reservation_kb import date_choice_kb
from core.keyboards.user_kb import (
    contact_request_kb,
    edit_profile_inline_kb,
    privacy_policy_inline_kb,
)
from core.states.user_states import ReservationStates
from core.utils.date_utils import format_date_ru

router = Router()


class ProfileStates(StatesGroup):
    waiting_for_name = State()
    waiting_for_phone = State()


@router.message(CommandStart())
async def start_command(message: types.Message, state: FSMContext):
    user = get_user(message.from_user.id)
    if user:
        await message.answer("Вы уже зарегистрированы. Открываю главное меню...", reply_markup=main_menu_kb)
        return

    await message.answer(
        "👤 Давайте начнем с регистрации.\nПожалуйста, введите ваше полное имя:",
        reply_markup=ReplyKeyboardRemove()
    )
    await state.set_state(ProfileStates.waiting_for_name)


@router.message(Command("privacy"))
@router.message(F.text == "🔐 Политика обработки данных")
async def show_privacy_policy(message: types.Message):
    await message.answer(
        f"📄 Политика обработки персональных данных доступна по ссылке:\n"
        f"<a href=\"{POLICY_URL}\">Открыть PDF</a>",
        reply_markup=privacy_policy_inline_kb(),
        parse_mode="HTML",
    )


@router.message(ProfileStates.waiting_for_name)
async def process_name(message: types.Message, state: FSMContext):
    await state.update_data(full_name=message.text)

    await message.answer(
        "Перед отправкой номера телефона ознакомьтесь с политикой обработки персональных данных.\n\n"
        f"📄 <a href=\"{POLICY_URL}\">Открыть PDF-документ</a>",
        reply_markup=privacy_policy_inline_kb(),
        parse_mode="HTML",
    )

    await message.answer(
        "Теперь, пожалуйста, отправьте ваш номер телефона, нажав кнопку ниже.\n\n"
        "Нажимая кнопку отправки контакта, вы подтверждаете, что ознакомились с "
        "политикой обработки персональных данных и соглашаетесь на обработку "
        "персональных данных в объеме, необходимом для регистрации и бронирования.",
        reply_markup=contact_request_kb()
    )

    await state.set_state(ProfileStates.waiting_for_phone)


@router.message(ProfileStates.waiting_for_phone, F.contact)
async def process_phone(message: types.Message, state: FSMContext):
    try:
        print("CONTACT HANDLER TRIGGERED")
        print("message.contact =", message.contact)
        print("message.from_user.id =", message.from_user.id)

        data = await state.get_data()
        print("state data =", data)

        full_name = data.get("full_name")
        phone = message.contact.phone_number
        user_id = message.from_user.id

        # Если хочешь принимать только свой контакт, оставь эту проверку
        if message.contact.user_id and message.contact.user_id != user_id:
            await message.answer(
                "❌ Пожалуйста, отправьте именно свой номер через кнопку ниже.",
                reply_markup=contact_request_kb()
            )
            return

        add_user(user_id, full_name, phone)

        await message.answer(
            "✅ Вы успешно зарегистрированы!",
            reply_markup=main_menu_kb
        )
        await state.clear()

    except Exception as e:
        print("ERROR IN process_phone:", repr(e))
        await message.answer(
            f"❌ Ошибка при сохранении номера: {e}"
        )

@router.message(F.text == "📋 Личный кабинет")
async def show_profile(message: types.Message):
    user = get_user(message.from_user.id)
    if not user:
        await message.answer("❌ Упс! Похоже, вы еще не зарегистрированы. Нажмите /start для начала.")
        return

    user_id, full_name, phone = user

    await message.answer(
        f"👤 <b>Ваши данные:</b>\n\n"
        f"📛 Имя: {full_name}\n"
        f"📞 Телефон: {phone}",
        reply_markup=edit_profile_inline_kb(),
        parse_mode="HTML",
    )


@router.callback_query(F.data == "edit_profile")
async def edit_profile_callback(callback: types.CallbackQuery, state: FSMContext):
    await callback.message.edit_text("✏️ Введите ваше новое полное имя:")
    await state.set_state(ProfileStates.waiting_for_name)
    await callback.answer()


@router.message(F.text == "🍽 Забронировать столик")
async def start_reservation_from_menu(message: types.Message, state: FSMContext):
    available = get_available_seat_options()
    if not available:
        await message.answer(
            "❌ К сожалению, сейчас нет доступных столов для бронирования.",
            reply_markup=main_menu_kb
        )
        await state.clear()
        return

    user = get_user(message.from_user.id)
    if not user:
        await message.answer("❗️Пожалуйста, сначала заполните данные в личном кабинете.")
        return

    await state.clear()
    await message.answer(
        "Супер! Давайте начнём бронирование 😊\n\nВыберите дату:",
        reply_markup=date_choice_kb(),
    )
    await state.set_state(ReservationStates.waiting_for_date)


@router.message(F.text == "📅 Открыть список бронирований")
async def show_reservations(message: types.Message, state: FSMContext):
    await state.clear()

    reservations = get_user_reservations(message.from_user.id)

    if not reservations:
        await message.answer("📭 У вас пока нет активных бронирований.")
        return

    for res in reservations:
        res_id, date, time, people_count = res

        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(text="✏️ Перенести", callback_data=f"edit_{res_id}"),
                    InlineKeyboardButton(text="❌ Отменить", callback_data=f"cancel_{res_id}"),
                ]
            ]
        )

        await message.answer(
            f"📅 <b>Бронирование №{res_id}:</b>\n"
            f"👥 Людей: {people_count}\n"
            f"📍 Дата: {format_date_ru(date)}\n"
            f"⏰ Время: {time}",
            reply_markup=kb,
            parse_mode="HTML",
        )


@router.message(ProfileStates.waiting_for_phone)
async def handle_invalid_input(message: types.Message):
    print("INVALID INPUT IN waiting_for_phone")
    print("message.text =", message.text)
    print("message.contact =", message.contact)

    warning_text = (
        "🔔 Пожалуйста, используйте кнопку ниже для отправки номера телефона.\n\n"
        "Важно: номер нужно отправить именно через кнопку, а не вводить вручную."
    )
    await message.answer(warning_text, reply_markup=contact_request_kb())