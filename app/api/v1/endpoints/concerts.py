from datetime import date, datetime
from uuid import UUID
from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session
from typing import Optional
from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.concert import Concert
from app.models.user import User
from app.schemas.concert import ConcertCreate, ConcertUpdate
from app.services.concert_service import get_concert_by_id, cancel_concert, update_concert
from app.services.integrations.weather import get_weather_for_venue
from app.api.v1.endpoints.ratings import get_rating_stats_for_concerts

router = APIRouter(prefix="/concerts", tags=["concerts"])


def _serialize_concert(concert: Concert, rating_info: dict | None = None) -> dict:
    info = rating_info or {}
    return {
        "id": concert.id,
        "title": concert.title,
        "venue": concert.venue,
        "city": concert.city,
        "state": concert.state,
        "date": concert.date,
        "time": concert.time,
        "description": concert.description,
        "genre": concert.genre,
        "owner_id": concert.owner_id,
        "capacity": concert.capacity,
        "max_seats_per_user": concert.max_seats_per_user,
        "reserved_count": concert.reserved_count,
        "image_url": concert.image_url,
        "cancelled": concert.cancelled,
        "created_at": concert.created_at,
        "mood": concert.mood,
        "average_rating": info.get("average_rating"),
        "rating_count": info.get("rating_count", 0),
    }


@router.post("/", status_code=status.HTTP_201_CREATED)
def create_concert(
    payload: ConcertCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Create a new concert with the authenticated user as the owner."""
    data = payload.model_dump()
    if isinstance(data.get("date"), datetime):
        data["date"] = data["date"].date()
    if data.get("description") is None:
        data["description"] = ""
    if data.get("genre") is None:
        data["genre"] = "Other"
    concert = Concert(
        **data,
        owner_id=current_user.id,
        created_at=date.today(),  # Fixes the created_at NOT NULL constraint violation
    )
    db.add(concert)
    db.commit()
    db.refresh(concert)
    return concert


@router.put("/{concert_id}", status_code=status.HTTP_200_OK)
@router.patch("/{concert_id}", status_code=status.HTTP_200_OK)
def update_existing_concert(
    concert_id: UUID,
    payload: ConcertUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Update a concert's details (only the concert owner is authorized)."""
    return update_concert(
        db=db,
        concert_id=str(concert_id),
        current_user_id=current_user.id,
        payload=payload,
    )


@router.get("/", status_code=status.HTTP_200_OK)
def list_concerts(
    owner_id: Optional[UUID] = None, 
    db: Session = Depends(get_db)
):
    """List all concerts, optionally filtered by the host's user ID."""
    query = db.query(Concert)
    
    if owner_id:
        query = query.filter(Concert.owner_id == str(owner_id))
        
    concerts = query.all()
    stats = get_rating_stats_for_concerts(db, [c.id for c in concerts])
    return [_serialize_concert(c, stats.get(c.id)) for c in concerts]


@router.get("/{concert_id}", status_code=status.HTTP_200_OK)
def read_concert(concert_id: UUID, db: Session = Depends(get_db)):
    """Fetch a specific concert by ID."""
    concert = get_concert_by_id(db=db, concert_id=str(concert_id))
    stats = get_rating_stats_for_concerts(db, [concert.id])
    return _serialize_concert(concert, stats.get(concert.id))


@router.patch("/{concert_id}/cancel", status_code=status.HTTP_200_OK)
def cancel_existing_concert(
    concert_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Cancel a concert (only the concert owner is authorized)."""
    return cancel_concert(
        db=db,
        concert_id=str(concert_id),
        current_user_id=current_user.id,
    )


@router.get("/{concert_id}/location-weather", status_code=status.HTTP_200_OK)
async def read_concert_location_and_weather(
    concert_id: UUID,
    db: Session = Depends(get_db),
):
    """Fetch Google Maps link, coordinates, and live weather for a concert's venue."""
    concert = get_concert_by_id(db=db, concert_id=str(concert_id))
    
    # Extract location fields, ignoring any that might be empty or missing
    location_parts = [
        getattr(concert, "venue", ""),
        getattr(concert, "city", ""),
        getattr(concert, "state", "")
    ]
    
    # Combines into "The Chapel, San Francisco, California"
    venue_query = ", ".join(part for part in location_parts if part)
    
    # Fallback just in case old database entries lack city/state fields
    if not venue_query:
        venue_query = getattr(concert, "location", "")

    return await get_weather_for_venue(venue_query)