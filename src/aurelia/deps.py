from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from aurelia.config import Settings
from aurelia.db import get_db
from aurelia.embeddings import Embedder
from aurelia.security import read_token
from aurelia.users.models import User

_bearer = HTTPBearer(auto_error=False)


def get_settings_dep(request: Request) -> Settings:
    return request.app.state.settings


def get_embedder_dep(request: Request) -> Embedder:
    return request.app.state.embedder


def current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings_dep),
) -> User:
    """Every request that touches personal data is checked against the signed-in user."""
    unauthorized = HTTPException(
        status.HTTP_401_UNAUTHORIZED, "not signed in", headers={"WWW-Authenticate": "Bearer"}
    )
    if creds is None:
        raise unauthorized
    user_id = read_token(creds.credentials, settings.secret_key)
    user = db.get(User, user_id) if user_id is not None else None
    if user is None:
        raise unauthorized
    return user
