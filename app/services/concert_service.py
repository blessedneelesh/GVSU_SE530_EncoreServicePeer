from datetime import datetime
from sqlalchemy.orm import Session
from fastapi import HTTPException, status
from app.models.concert import Concert
from app.schemas.concert import ConcertUpdate

def get_concert_by_id(db: Session, concert_id: str):
    """Fetches a concert by its UUID."""
    concert = db.query(Concert).filter(Concert.id == concert_id).first()
    if not concert:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Concert not found.")
    return concert


def update_concert(db: Session, concert_id: str, current_user_id: str, payload: ConcertUpdate):
    """
    Updates a concert's editable fields. Enforces that only the owner can edit it
    and that capacity is not reduced below existing reservations.
    """
    concert = get_concert_by_id(db, concert_id)

    if concert.owner_id != current_user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to edit this concert.",
        )

    updates = payload.model_dump(exclude_unset=True)

    if "capacity" in updates and updates["capacity"] is not None:
        if updates["capacity"] < concert.reserved_count:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Capacity cannot be less than current reserved seats ({concert.reserved_count}).",
            )

    new_capacity = updates.get("capacity") if updates.get("capacity") is not None else concert.capacity
    new_max_per_user = (
        updates.get("max_seats_per_user")
        if updates.get("max_seats_per_user") is not None
        else concert.max_seats_per_user
    )
    if new_max_per_user > new_capacity:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Max reservation per user cannot exceed seat capacity.",
        )

    for field, value in updates.items():
        if field == "date" and isinstance(value, datetime):
            value = value.date()
        elif field == "description" and value is None:
            value = ""
        elif field == "genre" and value is None:
            continue
        elif field != "image_url" and value is None:
            continue
        setattr(concert, field, value)

    db.commit()
    db.refresh(concert)
    return concert


def cancel_concert(db: Session, concert_id: str, current_user_id: str):
    """
    Cancels a concert. Enforces that only the owner can cancel it.
    """
    concert = get_concert_by_id(db, concert_id)

    # Business Rule: Only the owner can cancel the concert
    if concert.owner_id != current_user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, 
            detail="You do not have permission to cancel this concert."
        )

    # Business Rule: Prevent redundant cancellations (409 Conflict)
    if concert.cancelled:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, 
            detail="Concert is already cancelled."
        )

    # Update the database
    concert.cancelled = True
    db.commit()
    db.refresh(concert)
    
    return concert