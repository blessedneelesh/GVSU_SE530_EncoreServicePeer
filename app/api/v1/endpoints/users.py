"""Profile routes: view and edit your own profile, view someone else's public profile."""
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.api.deps import get_current_user
from app.core.security import hash_password, verify_password
from app.db.session import get_db
from app.models.user import User
from app.models.comment import Comment
from app.models.concert import Concert
from app.models.invoice import Invoice
from app.schemas.user import PasswordChange, UserPublic, UserResponse, UserUpdate

router = APIRouter(prefix="/users", tags=["users"])

# The /me routes must be declared before /{user_id}. FastAPI matches routes in
# order, and "me" would otherwise be tried as a user_id (and fail as a UUID).


@router.get("/me", response_model=UserResponse)
def read_me(current_user: User = Depends(get_current_user)) -> User:
    return current_user


@router.patch("/me", response_model=UserResponse)
def update_me(
    payload: UserUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> User:
    # exclude_unset: fields the client didn't send stay as they are.
    # exclude_none: an explicit null also means "no change", because these
    # are NOT NULL columns. Send "" to clear a bio.
    updates = payload.model_dump(exclude_unset=True, exclude_none=True)

    if "username" in updates and updates["username"] != current_user.username:
        existing_username = (
            db.query(User)
            .filter(User.username == updates["username"], User.id != current_user.id)
            .first()
        )
        if existing_username:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Username is already taken.",
            )

    if "email" in updates and updates["email"] != current_user.email:
        existing_email = (
            db.query(User)
            .filter(User.email == updates["email"], User.id != current_user.id)
            .first()
        )
        if existing_email:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Email address is already in use.",
            )

    for field, value in updates.items():
        setattr(current_user, field, value)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username or email address is already in use.",
        )

    db.refresh(current_user)
    return current_user


@router.put("/me/password", status_code=status.HTTP_200_OK)
def change_password(
    payload: PasswordChange,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    if not verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect.",
        )

    current_user.password_hash = hash_password(payload.new_password)
    db.commit()
    return {"message": "Password updated successfully."}


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
def delete_me(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """Permanently delete the authenticated user's account and registration from the database."""
    # Release any seats the user reserved on other concerts before deleting their reservations.
    reserved_by_concert = (
        db.query(Invoice.concert_id, func.sum(Invoice.seats))
        .filter(Invoice.user_id == current_user.id)
        .group_by(Invoice.concert_id)
        .all()
    )
    for concert_id, seat_total in reserved_by_concert:
        concert = db.get(Concert, concert_id)
        if concert is not None and concert.owner_id != current_user.id:
            concert.reserved_count = max(0, concert.reserved_count - int(seat_total or 0))

    # Concerts reference users.id with ON DELETE RESTRICT, so remove owned concerts first.
    # synchronize_session="fetch" evicts deleted concerts from the SQLAlchemy identity map.
    db.query(Concert).filter(Concert.owner_id == current_user.id).delete(synchronize_session="fetch")

    # Deleting the user cascades to user_roles, refresh_tokens, revoked_tokens, reservations, and comments.
    db.delete(current_user)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{user_id}", response_model=UserPublic)
def read_user(user_id: UUID, db: Session = Depends(get_db)) -> User:
    # UUID so malformed ids get a 422 before any DB query; str() for the String(36) column.
    user = db.get(User, str(user_id))
    # Deactivated accounts look the same as missing ones.
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return user

@router.get("/{user_id}/activity", status_code=status.HTTP_200_OK)
def get_user_activity(user_id: UUID, db: Session = Depends(get_db)):
    """
    Get a user's public comment history, including the concert titles they commented on.
    Executes a 3-table inner join: Users -> Comments -> Concerts.
    """
    results = (
        db.query(
            User.username, 
            Comment.text, 
            Comment.created_at, 
            Concert.id.label("concert_id"), 
            Concert.title.label("concert_title")
        )
        .join(Comment, User.id == Comment.user_id)     # Join 1: Users to Comments
        .join(Concert, Comment.concert_id == Concert.id) # Join 2: Comments to Concerts
        .filter(User.id == str(user_id))
        .order_by(Comment.created_at.desc())
        .all()
    )
    
    # Package it cleanly for the frontend
    return [
        {
            "username": row.username,
            "comment_text": row.text,
            "created_at": row.created_at,
            "concert_id": row.concert_id,
            "concert_title": row.concert_title
        }
        for row in results
    ]