import asyncio
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.exc import OperationalError
from sqlalchemy import text

from .config import get_settings

async def wait_for_db(timeout: int = 30) -> None:
    settings = get_settings()
    engine = create_async_engine(settings.db_url, echo=False)

    for attempt in range(timeout):
        try:
            async with engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
            await engine.dispose()
            print("DB is available")
            return
        except OperationalError:
            # база ещё не приняла подключения
            await asyncio.sleep(1)
        except Exception as e:
            # для отладки можно временно вывести тип ошибки
            print("wait_for_db error:", repr(e))
            await asyncio.sleep(1)

    raise RuntimeError("Database is not available after waiting")
