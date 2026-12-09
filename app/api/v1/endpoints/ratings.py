from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.concert import Concert
from app.models.invoice import Invoice
from app.models.rating import Rating
from app.models.user import User
from app.schemas.rating import ConcertRatingSummary, RatingUpsert

router = APIRouter(tags=["ratings"])


def get_rating_stats_for_concerts(
    db: Session,
    concert_ids: list[str],
    user_id: str | None = None,
) -> dict[str, dict[str, float | int | None]]:
    """Return {concert_id: {average_rating, rating_count, user_rating}} for a batch of concert IDs."""
    if not concert_ids:
        return {}

    unique_ids = list(dict.fromkeys(concert_ids))
    stats: dict[str, dict[str, float | int | None]] = {
        cid: {"average_rating": None, "rating_count": 0, "user_rating": None}
        for cid in unique_ids
    }

    agg_rows = (
        db.query(
            Rating.concert_id,
            func.avg(Rating.rating).label("avg_rating"),
            func.count(Rating.id).label("rating_count"),
        )
        .filter(Rating.concert_id.in_(unique_ids))
        .group_by(Rating.concert_id)
        .all()
    )
    for row in agg_rows:
        stats[row.concert_id]["average_rating"] = (
            round(float(row.avg_rating), 2) if row.avg_rating is not None else None
        )
        stats[row.concert_id]["rating_count"] = int(row.rating_count or 0)

    if user_id:
        user_rows = (
            db.query(Rating.concert_id, Rating.rating)
            .filter(Rating.concert_id.in_(unique_ids), Rating.user_id == user_id)
            .all()
        )
        for row in user_rows:
            stats[row.concert_id]["user_rating"] = float(row.rating)

    return stats


def _get_single_concert_summary(
    db: Session,
    concert_id: str,
    user_id: str | None = None,
) -> ConcertRatingSummary:
    stats = get_rating_stats_for_concerts(db, [concert_id], user_id=user_id).get(
        concert_id,
        {"average_rating": None, "rating_count": 0, "user_rating": None},
    )
    return ConcertRatingSummary(
        concert_id=concert_id,
        average_rating=stats["average_rating"],
        rating_count=int(stats["rating_count"] or 0),
        user_rating=stats["user_rating"],
    )


@router.get("/concerts/{concert_id}/rating", response_model=ConcertRatingSummary, status_code=status.HTTP_200_OK)
def get_concert_rating(concert_id: UUID, db: Session = Depends(get_db)) -> ConcertRatingSummary:
    """Get the average rating and rating count for a specific concert."""
    cid = str(concert_id)
    if db.get(Concert, cid) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Concert not found.")
    return _get_single_concert_summary(db, cid)


@router.put("/concerts/{concert_id}/rating", response_model=ConcertRatingSummary, status_code=status.HTTP_200_OK)
@router.post("/concerts/{concert_id}/rating", response_model=ConcertRatingSummary, status_code=status.HTTP_200_OK)
def rate_concert(
    concert_id: UUID,
    payload: RatingUpsert,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ConcertRatingSummary:
    """Create or update the authenticated user's rating (0–5 in 0.5 steps) for a reserved concert."""
    cid = str(concert_id)
    if db.get(Concert, cid) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Concert not found.")

    has_reservation = (
        db.query(Invoice.id)
        .filter(Invoice.concert_id == cid, Invoice.user_id == current_user.id)
        .first()
    )
    if not has_reservation:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only rate events you have reserved.",
        )

    now = datetime.now(UTC).replace(tzinfo=None)
    decimal_rating = Decimal(f"{payload.rating:.1f}")

    existing = (
        db.query(Rating)
        .filter(Rating.concert_id == cid, Rating.user_id == current_user.id)
        .first()
    )
    if existing:
        existing.rating = decimal_rating
        existing.updated_at = now
    else:
        db.add(
            Rating(
                concert_id=cid,
                user_id=current_user.id,
                rating=decimal_rating,
                created_at=now,
                updated_at=now,
            )
        )

    db.commit()
    return _get_single_concert_summary(db, cid, user_id=current_user.id)
