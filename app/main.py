import asyncio
import logging
from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.enums import ParseMode
from aiogram.client.default import DefaultBotProperties  # NEW

from .config import get_settings
from .db import init_db
from .handlers import router
from .wait_for_db import wait_for_db

async def main() -> None:
    logging.basicConfig(level=logging.INFO)
    settings = get_settings()

    await wait_for_db()
    await init_db()

    bot = Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),  # вместо parse_mode=
    )
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(router)

    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
