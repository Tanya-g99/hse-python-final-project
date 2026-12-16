"""Все маршруты сервиса"""

from fastapi import APIRouter

from app.api import (
    auth,
    cart,
    catalog,
    orders,
    promotions,
    reviews,
    users,
    views,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(catalog.router)
api_router.include_router(reviews.router)
api_router.include_router(cart.router)
api_router.include_router(orders.router)
api_router.include_router(promotions.router)
api_router.include_router(views.router)
