import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()

@dataclass
class Settings:
    bot_token: str
    admins: list[int]
    db_url: str

def get_settings() -> Settings:
    token = os.getenv("BOT_TOKEN", "")
    admins_raw = os.getenv("ADMINS", "")
    admins = [int(x.strip()) for x in admins_raw.split(",") if x.strip()]
    db_user = os.getenv("DB_USER")
    db_pass = os.getenv("DB_PASS")
    db_host = os.getenv("DB_HOST")
    db_port = os.getenv("DB_PORT")
    db_name = os.getenv("DB_NAME")
    db_url = (
        f"postgresql+asyncpg://{db_user}:{db_pass}@{db_host}:{db_port}/{db_name}"
    )
    return Settings(bot_token=token, admins=admins, db_url=db_url)
