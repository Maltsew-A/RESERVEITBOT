import asyncio

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from core.config import load_config
from core.logging import setup_logging
from core.handlers import admin, user, reservation, support
from core.database.database import init_db, init_user_table, init_tables_table, clear_old_reservations, \
    init_table_statuses_table

config = load_config()
bot = Bot(
    token=config.token,
    default=DefaultBotProperties(parse_mode=ParseMode.HTML),
)

dp = Dispatcher()

dp.include_router(support.router)
dp.include_router(user.router)
dp.include_router(reservation.router)
dp.include_router(admin.router)


async def main():
    setup_logging()
    init_db()
    init_user_table()
    init_tables_table()
    clear_old_reservations()
    init_table_statuses_table()
    print("Бот запущен")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
