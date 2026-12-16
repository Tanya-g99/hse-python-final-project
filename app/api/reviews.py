"""Отзывы"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.review import Review
from app.models.user import User
from app.schemas.review import ReviewIn, ReviewOut, ReviewUpdate

router = APIRouter(tags=["reviews"])


def _review_out(review: Review) -> ReviewOut:
    return ReviewOut(
        id=review.id,
        user_id=review.user_id,
        product_id=review.product_id,
        first_name=review.user.first_name,
        last_name=review.user.last_name,
        text=review.text,
        rating=review.rating,
        created_at=review.created_at,
    )


async def _review_or_404(review_id: int, db: AsyncSession) -> Review:
    review = await db.scalar(
        select(Review).where(Review.id == review_id).options(selectinload(Review.user))
    )
    if review is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Отзыв не найден")
    return review


def _own(review: Review, user: User) -> None:
    if review.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Чужой отзыв")


@router.get("/products/{product_id}/reviews", response_model=list[ReviewOut])
async def list_reviews(product_id: int, db: AsyncSession = Depends(get_db)) -> list[ReviewOut]:
    # Читает любой запрос
    from app.api.catalog import _product_or_404

    await _product_or_404(product_id, db)
    rows = await db.scalars(
        select(Review)
        .where(Review.product_id == product_id)
        .options(selectinload(Review.user))
        .order_by(Review.id)
    )
    return [_review_out(item) for item in rows]


@router.post(
    "/products/{product_id}/reviews",
    response_model=ReviewOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_review(
    product_id: int,
    body: ReviewIn,
    db: AsyncSession = Depends(get_db),
    # Пишет вошедший пользователь
    user: User = Depends(get_current_user),
) -> ReviewOut:
    from app.api.catalog import _product_or_404

    await _product_or_404(product_id, db)
    review = Review(user_id=user.id, product_id=product_id, text=body.text, rating=body.rating)
    db.add(review)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        # Один отзыв этого пользователя на этот товар уже есть
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Отзыв уже есть",
        ) from None
    return _review_out(await _review_or_404(review.id, db))


@router.patch("/reviews/{review_id}", response_model=ReviewOut)
async def update_review(
    review_id: int,
    body: ReviewUpdate,
    db: AsyncSession = Depends(get_db),
    # Изменяет только автор
    user: User = Depends(get_current_user),
) -> ReviewOut:
    review = await _review_or_404(review_id, db)
    _own(review, user)
    # Меняем только присланные поля
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(review, field, value)
    await db.commit()
    return _review_out(await _review_or_404(review.id, db))


@router.delete("/reviews/{review_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_review(
    review_id: int,
    db: AsyncSession = Depends(get_db),
    # Удаляет только автор
    user: User = Depends(get_current_user),
) -> None:
    review = await _review_or_404(review_id, db)
    _own(review, user)
    await db.delete(review)
    await db.commit()
