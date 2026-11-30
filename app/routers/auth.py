from typing import Annotated

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import DEFAULT_DATA_SOURCE_ID
from app.database import get_db, session_for_path
from app.deps import get_current_user
from app.errors import APIError
from app.models import User
from app.schemas.auth import (
    AuthUser,
    ChangePasswordRequest,
    CurrentUser,
    LoginRequest,
    LoginResponse,
)
from app.security import create_access_token, hash_password, verify_password
from app.services import datasources

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _source_label(db: Session) -> tuple[str, str]:
    source_id = str(db.info.get("data_source_id") or DEFAULT_DATA_SOURCE_ID)
    source = datasources.get_source(source_id)
    return source_id, source.name if source else source_id


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest) -> LoginResponse:
    """Authenticate inside the data source selected on the login screen."""
    source = datasources.get_source(payload.data_source)
    if source is None:
        raise APIError(
            404,
            "DATASOURCE_NOT_FOUND",
            "The selected data source does not exist.",
        )
    if not source.available:
        raise APIError(
            409,
            "DATASOURCE_UNAVAILABLE",
            "The selected data source file is missing.",
        )

    db = session_for_path(source.path)
    try:
        user = db.scalar(select(User).where(User.username == payload.username))
        if (
            user is None
            or not user.is_active
            or not verify_password(payload.password, user.password_hash)
        ):
            raise APIError(
                401,
                "AUTH_INVALID_CREDENTIALS",
                "The username or password is incorrect.",
            )

        token, expires_in = create_access_token(
            user.id, user.role, source.id
        )
        return LoginResponse(
            access_token=token,
            expires_in=expires_in,
            user=AuthUser(
                id=user.id,
                username=user.username,
                display_name=user.display_name,
                role=user.role,
            ),
            data_source=source.id,
            data_source_name=source.name,
        )
    finally:
        db.close()


@router.get("/me", response_model=CurrentUser)
def current_user(
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> CurrentUser:
    source_id, source_name = _source_label(db)
    return CurrentUser(
        id=user.id,
        username=user.username,
        display_name=user.display_name,
        role=user.role,
        is_active=user.is_active,
        data_source=source_id,
        data_source_name=source_name,
    )


@router.post("/change-password", status_code=204)
def change_password(
    payload: ChangePasswordRequest,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    if not verify_password(payload.current_password, user.password_hash):
        raise APIError(
            400, "INVALID_CURRENT_PASSWORD", "The current password is incorrect."
        )
    user.password_hash = hash_password(payload.new_password)
    db.commit()
    return Response(status_code=204)
