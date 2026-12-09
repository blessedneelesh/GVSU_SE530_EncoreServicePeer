from pydantic import BaseModel, Field, field_validator


class RatingUpsert(BaseModel):
    rating: float = Field(ge=0.0, le=5.0, description="Rating from 0 to 5 in 0.5 increments.")

    @field_validator("rating")
    @classmethod
    def validate_half_step(cls, v: float) -> float:
        doubled = v * 2
        if not doubled.is_integer():
            raise ValueError("Rating must be in 0.5 increments between 0 and 5 (e.g. 0, 0.5, 1, 1.5, ..., 5).")
        return round(v, 1)


class ConcertRatingSummary(BaseModel):
    concert_id: str
    average_rating: float | None = None
    rating_count: int = 0
    user_rating: float | None = None
