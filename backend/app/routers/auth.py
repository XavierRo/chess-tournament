from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import Player
from app.schemas import TokenOut, PlayerOut
from app.auth import create_jwt_token, get_current_player
from app.lichess import (
    build_auth_url, exchange_code_for_token, get_lichess_profile,
    extract_rating, check_team_membership,
)
from app.config import settings

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/lichess/url")
def get_lichess_auth_url():
    """
    Return the Lichess OAuth2 authorization URL with PKCE challenge.
    The code_verifier is stored server-side, keyed by state.
    """
    url, state = build_auth_url()
    return {"url": url, "state": state}


@router.get("/lichess/callback")
async def lichess_callback(
    code: str = Query(...),
    state: str = Query(...),
    db: Session = Depends(get_db),
):
    """
    Handle Lichess OAuth2 PKCE callback.
    Exchange code + code_verifier for token, fetch profile,
    check team membership, create JWT.
    """
    # Exchange code for Lichess access token (PKCE: sends code_verifier)
    access_token = await exchange_code_for_token(code, state)
    if not access_token:
        raise HTTPException(
            status_code=400,
            detail="Failed to exchange code for token. Invalid state or code."
        )

    # Fetch Lichess profile via GET /api/account
    profile = await get_lichess_profile(access_token)
    if not profile:
        raise HTTPException(status_code=400, detail="Failed to fetch Lichess profile")

    lichess_username = profile.get("username")
    if not lichess_username:
        raise HTTPException(status_code=400, detail="No username in Lichess profile")

    # Check team membership
    is_member = await check_team_membership(lichess_username, settings.lichess_team_id)

    import logging
    logger = logging.getLogger("auth")
    logger.info(f"OAuth callback: user={lichess_username}, team={settings.lichess_team_id}, is_member={is_member}")

    # Find if player is registered in tournament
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

    # Create our own JWT for the app
    jwt_token = create_jwt_token(player.lichess_username)

    player_out = PlayerOut.model_validate(player)
    player_out.score = player.score

    return TokenOut(
        access_token=jwt_token,
        player=player_out,
        is_team_member=is_member,
    )


@router.get("/me", response_model=PlayerOut)
def get_me(player: Player = Depends(get_current_player)):
    """Return the currently authenticated player."""
    return player


@router.get("/me/team-check")
async def check_my_team(player: Player = Depends(get_current_player)):
    """Re-check team membership for the current player."""
    is_member = await check_team_membership(
        player.lichess_username, settings.lichess_team_id
    )
    return {
        "is_team_member": is_member,
        "team_id": settings.lichess_team_id,
    }
