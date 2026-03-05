from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import Player
from app.schemas import TokenOut, PlayerOut
from app.auth import create_jwt_token, get_current_player
from app.lichess import exchange_code_for_token, get_lichess_profile, extract_rating
from app.config import settings

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/lichess/url")
def get_lichess_auth_url():
    """Return the Lichess OAuth2 authorization URL."""
    url = (
        f"https://lichess.org/oauth?"
        f"client_id={settings.lichess_client_id}"
        f"&redirect_uri={settings.lichess_redirect_uri}"
        f"&response_type=code"
        f"&scope=preference:read"
    )
    return {"url": url}


@router.get("/lichess/callback")
async def lichess_callback(
    code: str = Query(...),
    db: Session = Depends(get_db),
):
    """
    Handle Lichess OAuth2 callback.
    Exchange code for token, fetch profile, create JWT.
    """
    # Exchange code for Lichess access token
    access_token = await exchange_code_for_token(code)
    if not access_token:
        raise HTTPException(status_code=400, detail="Failed to exchange code for token")

    # Fetch Lichess profile
    profile = await get_lichess_profile(access_token)
    if not profile:
        raise HTTPException(status_code=400, detail="Failed to fetch Lichess profile")

    lichess_username = profile.get("username")
    if not lichess_username:
        raise HTTPException(status_code=400, detail="No username in Lichess profile")

    # Find or check if player is registered in tournament
    player = db.query(Player).filter(
        Player.lichess_username.ilike(lichess_username)
    ).first()

    if not player:
        raise HTTPException(
            status_code=403,
            detail=f"Player '{lichess_username}' is not registered in the tournament"
        )

    # Update rating from Lichess
    rating = extract_rating(profile)
    player.lichess_rating = rating
    db.commit()
    db.refresh(player)

    # Create JWT
    jwt_token = create_jwt_token(player.lichess_username)

    return TokenOut(
        access_token=jwt_token,
        player=PlayerOut.model_validate(player),
    )


@router.get("/me", response_model=PlayerOut)
def get_me(player: Player = Depends(get_current_player)):
    """Return the currently authenticated player."""
    return player
