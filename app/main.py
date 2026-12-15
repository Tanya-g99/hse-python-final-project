import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.core.config import get_settings
from app.db.migrate import upgrade_database
from app.db.session import dispose_engine, init_engine


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Миграции обычные, не асинхронные, поэтому выносим из цикла событий
    await asyncio.to_thread(upgrade_database)
    init_engine(get_settings().database_url)
    yield
    await dispose_engine()


app = FastAPI(title="Интернет-магазин", lifespan=lifespan)


@app.get("/health")
async def health():
    return {"status": "ok"}
