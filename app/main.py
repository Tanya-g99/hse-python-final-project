import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.router import api_router
from app.core.config import get_settings
from app.db.migrate import upgrade_database
from app.db.session import dispose_engine, init_engine
from app.services.events import restore_start_timers, start_listener
from app.services.users import ensure_admin


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Миграции обычные, не асинхронные, поэтому выносим из цикла событий
    await asyncio.to_thread(upgrade_database)
    init_engine(get_settings().database_url)
    await ensure_admin()
    stop = asyncio.Event()
    listener = start_listener(stop)
    await restore_start_timers()
    yield
    stop.set()
    listener.cancel()
    await asyncio.gather(listener, return_exceptions=True)
    await dispose_engine()


app = FastAPI(title="Интернет-магазин", lifespan=lifespan)
app.include_router(api_router)


@app.get("/health")
async def health():
    return {"status": "ok"}
