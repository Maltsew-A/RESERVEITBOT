import asyncio
from typing import Dict, Set, Tuple

from aiogram import Router, F, types, Bot
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey, BaseStorage
from aiogram.types import Message, CallbackQuery, ReplyKeyboardRemove

from core.config import load_config
from core.database.database import get_user
from core.keyboards.main_menu_kb import main_menu_kb
from core.keyboards.support_kb import support_reply_kb, chat_exit_kb
from core.states.support_states import SupportState

router = Router()

config = load_config()
ADMIN_IDS = [config.admin_id]

# user_ids, которые уже в активном чате
engaged_users: Set[int] = set()

# pending запросы (пользователь нажал "чат", но админ еще не принял)
pending_users: Set[int] = set()

# admin_id -> user_id
active_chats: Dict[int, int] = {}

# user_id -> admin_id
reverse_chats: Dict[int, int] = {}

# user_id -> (storage, bot_id)
chat_ctx: Dict[int, Tuple[BaseStorage, int]] = {}

# user_id -> asyncio.Task (таймер автозавершения)
chat_timeouts: Dict[int, asyncio.Task] = {}


async def _clear_fsm(storage: BaseStorage, bot_id: int, chat_id: int, user_id: int):
    if not storage or not bot_id:
        return
    ctx = FSMContext(storage=storage, key=StorageKey(bot_id=bot_id, chat_id=chat_id, user_id=user_id))
    await ctx.clear()


async def _force_end_chat(user_id: int, admin_id: int, bot: Bot, reason_user: str, reason_admin: str):
    pending_users.discard(user_id)
    engaged_users.discard(user_id)

    active_chats.pop(admin_id, None)
    reverse_chats.pop(user_id, None)

    task = chat_timeouts.pop(user_id, None)
    if task:
        task.cancel()

    storage, bot_id = chat_ctx.pop(user_id, (None, None))

    # Чистим FSM (и пользователю, и админу)
    await _clear_fsm(storage, bot_id, chat_id=user_id, user_id=user_id)
    await _clear_fsm(storage, bot_id, chat_id=admin_id, user_id=admin_id)

    try:
        await bot.send_message(user_id, reason_user, reply_markup=main_menu_kb)
    except Exception:
        pass

    try:
        await bot.send_message(admin_id, reason_admin, reply_markup=ReplyKeyboardRemove())
    except Exception:
        pass


async def auto_end_chat(user_id: int, admin_id: int, bot: Bot):
    await asyncio.sleep(300)  # 5 минут

    if reverse_chats.get(user_id) == admin_id:
        await _force_end_chat(
            user_id=user_id,
            admin_id=admin_id,
            bot=bot,
            reason_user="🕒 Чат был завершён автоматически из-за отсутствия активности.",
            reason_admin="🕒 Чат был завершён автоматически из-за отсутствия активности.",
        )


async def _reset_timeout(user_id: int, admin_id: int, bot: Bot):
    task = chat_timeouts.get(user_id)
    if task:
        task.cancel()
    chat_timeouts[user_id] = asyncio.create_task(auto_end_chat(user_id, admin_id, bot))


@router.message(Command("support"))
@router.message(F.text == "💬 Чат с администратором")
async def request_support_chat(message: Message, state: FSMContext):
    user_id = message.from_user.id

    if user_id in ADMIN_IDS:
        await message.answer("Эта команда предназначена для пользователей.")
        return

    user = get_user(user_id)
    if not user:
        await message.answer("❗️Сначала зарегистрируйтесь через /start и заполните данные.")
        return

    _, full_name, phone = user

    if user_id in engaged_users:
        await message.answer("ℹ️ Вы уже находитесь в чате с администратором.", reply_markup=chat_exit_kb())
        return

    if user_id in pending_users:
        await message.answer("ℹ️ Ваш запрос уже отправлен. Ожидайте, когда администратор подключится.")
        return

    pending_users.add(user_id)

    for admin_id in ADMIN_IDS:
        await message.bot.send_message(
            admin_id,
            "👤 Запрос на чат с администратором.\n\n"
            f"Имя: {full_name}\n"
            f"Телефон: {phone}\n"
            f"ID: {user_id}",
            reply_markup=support_reply_kb(user_id),
        )

    await message.answer("✅ Запрос отправлен администратору. Ожидайте подключения.")


@router.callback_query(F.data.startswith("support_reply_"))
async def accept_support(callback: CallbackQuery, state: FSMContext):
    admin_id = callback.from_user.id
    if admin_id not in ADMIN_IDS:
        await callback.answer("У вас нет прав.", show_alert=True)
        return

    if admin_id in active_chats:
        await callback.answer("У вас уже есть активный чат. Завершите его, чтобы принять новый.", show_alert=True)
        return

    user_id = int(callback.data.replace("support_reply_", "", 1))

    if user_id in engaged_users:
        await callback.answer("Пользователь уже в чате с другим администратором.", show_alert=True)
        return

    pending_users.discard(user_id)

    active_chats[admin_id] = user_id
    reverse_chats[user_id] = admin_id
    engaged_users.add(user_id)

    chat_ctx[user_id] = (state.storage, callback.bot.id)

    await callback.message.answer(
        "📨 Вы подключились к чату. Напишите сообщение пользователю.",
        reply_markup=chat_exit_kb(),
    )

    await callback.bot.send_message(
        user_id,
        "🧑‍💼 Администратор подключился к чату. Можете написать сообщение.",
        reply_markup=chat_exit_kb(),
    )

    await state.set_state(SupportState.waiting_for_admin_message)

    user_fsm = FSMContext(
        storage=state.storage,
        key=StorageKey(bot_id=callback.bot.id, chat_id=user_id, user_id=user_id),
    )
    await user_fsm.set_state(SupportState.waiting_for_user_message)

    await _reset_timeout(user_id, admin_id, callback.bot)
    await callback.answer("Чат начат.")


@router.message(StateFilter(SupportState.waiting_for_admin_message))
async def admin_chat_message(message: Message, state: FSMContext):
    admin_id = message.from_user.id
    user_id = active_chats.get(admin_id)

    if message.text == "❌ Завершить чат":
        await end_chat(message, state)
        return

    if not user_id:
        await message.answer("❌ Чат не активен. Примите запрос пользователя заново.")
        return

    try:
        if message.text:
            await message.bot.send_message(user_id, f"💬 {message.text}")
        else:
            await message.copy_to(chat_id=user_id)
    except Exception:
        await message.answer("❌ Не удалось отправить сообщение пользователю.")
        return

    await _reset_timeout(user_id, admin_id, message.bot)


@router.message(StateFilter(SupportState.waiting_for_user_message))
async def user_chat_message(message: Message, state: FSMContext):
    user_id = message.from_user.id
    admin_id = reverse_chats.get(user_id)

    if message.text == "❌ Завершить чат":
        await end_chat(message, state)
        return

    if not admin_id:
        await message.answer("❌ Чат с администратором не активен.", reply_markup=main_menu_kb)
        await state.clear()
        return

    try:
        if message.text:
            await message.bot.send_message(admin_id, f"💬 {message.text}")
        else:
            await message.copy_to(chat_id=admin_id)
    except Exception:
        await message.answer("❌ Не удалось отправить сообщение администратору.")
        return

    await _reset_timeout(user_id, admin_id, message.bot)


@router.message(F.text == "❌ Завершить чат")
async def end_chat(message: Message, state: FSMContext):
    sender_id = message.from_user.id

    if sender_id in ADMIN_IDS:
        admin_id = sender_id
        user_id = active_chats.get(admin_id)
    else:
        user_id = sender_id
        admin_id = reverse_chats.get(user_id)

    if not user_id or not admin_id:
        await state.clear()
        await message.answer(
            "ℹ️ Активного чата нет.",
            reply_markup=main_menu_kb if sender_id not in ADMIN_IDS else ReplyKeyboardRemove(),
        )
        return

    await _force_end_chat(
        user_id=user_id,
        admin_id=admin_id,
        bot=message.bot,
        reason_user="🛑 Чат завершён.",
        reason_admin="🛑 Чат завершён.",
    )
    await state.clear()
