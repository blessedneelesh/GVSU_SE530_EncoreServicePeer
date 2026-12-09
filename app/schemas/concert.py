from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field, field_validator, model_validator

ALLOWED_MOODS = {"Sad", "Angry", "Happy"}


class ConcertCreate(BaseModel):
    title: str
    venue: str
    city: str
    state: str
    date: datetime
    time: str
    capacity: int = Field(gt=0, description="Total seating capacity must be greater than 0.")
    max_seats_per_user: int = Field(default=4, gt=0, description="Maximum seats a single user can reserve.")
    mood: str
    
    # Optional fields in payload
    description: Optional[str] = None
    genre: Optional[str] = None
    image_url: Optional[str] = None

    @field_validator('mood')
    @classmethod
    def validate_mood(cls, v: str) -> str:
        if v not in ALLOWED_MOODS:
            raise ValueError(f"Mood must be exactly one of: 'Sad', 'Angry', or 'Happy'. Received: '{v}'")
        return v

    @model_validator(mode="after")
    def validate_max_seats(self):
        if self.max_seats_per_user > self.capacity:
            raise ValueError("max_seats_per_user cannot exceed capacity.")
        return self


class ConcertUpdate(BaseModel):
    title: Optional[str] = None
    venue: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    date: Optional[datetime] = None
    time: Optional[str] = None
    capacity: Optional[int] = Field(default=None, gt=0, description="Total seating capacity must be greater than 0.")
    max_seats_per_user: Optional[int] = Field(default=None, gt=0, description="Maximum seats a single user can reserve.")
    mood: Optional[str] = None
    description: Optional[str] = None
    genre: Optional[str] = None
    image_url: Optional[str] = None

    @field_validator('mood')
    @classmethod
    def validate_mood(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in ALLOWED_MOODS:
            raise ValueError(f"Mood must be exactly one of: 'Sad', 'Angry', or 'Happy'. Received: '{v}'")
        return v
