from datetime import datetime, timedelta, timezone
from typing import Optional
from fastapi import Depends, HTTPException, Header
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import JWTError, jwt
from sqlalchemy.orm import Session
from app.config import settings
from app.database import get_db
from app.models import Player

security = HTTPBearer(auto_error=False)


def create_jwt_token(lichess_username: str) -> str:
    """Create a JWT token for an authenticated player."""
    expire = datetime.now(timezone.utc) + timedelta(hours=settings.jwt_expiration_hours)
    payload = {
        "sub": lichess_username,
        "exp": expire,
    }
    return jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)


def get_current_player(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: Session = Depends(get_db),
) -> Player:
    """Extract current player from JWT token."""
    if not credentials:
        raise HTTPException(status_code=401, detail="Not authenticated")
    try:
        payload = jwt.decode(
            credentials.credentials, settings.secret_key, algorithms=[settings.jwt_algorithm]
        )
        username: str = payload.get("sub")
        if username is None:
            raise HTTPException(status_code=401, detail="Invalid token")
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")

    player = db.query(Player).filter(Player.lichess_username == username).first()
    if player is None:
        raise HTTPException(status_code=404, detail="Player not found in tournament")
    return player


def get_optional_player(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: Session = Depends(get_db),
) -> Optional[Player]:
    """Extract current player if authenticated, None otherwise."""
    if not credentials:
        return None
    try:
        return get_current_player(credentials, db)
    except HTTPException:
        return None


def require_admin(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
):
    """Verify the request has a valid admin token."""
    if not credentials:
        raise HTTPException(status_code=401, detail="Admin token required")
    if credentials.credentials != settings.admin_token:
        raise HTTPException(status_code=403, detail="Invalid admin token")
    return True
