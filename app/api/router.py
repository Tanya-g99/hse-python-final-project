"""Все маршруты сервиса"""

from fastapi import APIRouter

from app.api import auth, catalog

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(catalog.router)
