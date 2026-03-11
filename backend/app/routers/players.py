from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session, joinedload
from app.database import get_db
from app.models import Player, Pairing, PairingStatus, PairingResult, RoundStatus
from app.schemas import PlayerOut, MyGameHistory
from app.auth import get_optional_player
from pydantic import BaseModel
from typing import Optional

router = APIRouter(prefix="/players", tags=["players"])


class PlayerTournamentCard(BaseModel):
    player: PlayerOut
    score: float
    wins: int
    draws: int
    losses: int
    history: list[MyGameHistory] = []


@router.get("/", response_model=list[PlayerOut])
def list_players(db: Session = Depends(get_db)):
    """List all players in the tournament."""
    players = db.query(Player).order_by(Player.lichess_rating.desc()).all()
    result = []
    for p in players:
        out = PlayerOut.model_validate(p)
        out.score = p.score
        result.append(out)
    return result


@router.get("/{player_id}", response_model=PlayerOut)
def get_player(player_id: int, db: Session = Depends(get_db)):
    """Get a specific player by ID."""
    player = db.query(Player).filter(Player.id == player_id).first()
    if not player:
        raise HTTPException(status_code=404, detail="Player not found")
    out = PlayerOut.model_validate(player)
    out.score = player.score
    return out


@router.get("/{player_id}/tournament-card", response_model=PlayerTournamentCard)
def get_player_tournament_card(player_id: int, db: Session = Depends(get_db)):
    """Get a player's tournament card with match history."""
    player = db.query(Player).filter(Player.id == player_id).first()
    if not player:
        raise HTTPException(status_code=404, detail="Player not found")

    wins = 0
    draws = 0
    losses = 0
    history: list[MyGameHistory] = []

    all_pairings = (
        db.query(Pairing)
        .options(
            joinedload(Pairing.white_player),
            joinedload(Pairing.black_player),
            joinedload(Pairing.round),
        )
        .filter(
            (Pairing.white_player_id == player.id) |
            (Pairing.black_player_id == player.id)
        )
        .all()
    )

    for p in sorted(all_pairings, key=lambda x: x.round.round_number):
        is_white = p.white_player_id == player.id
        color = "white" if is_white else "black"

        if is_white:
            opponent = p.black_player
        else:
            opponent = p.white_player

        if p.status == PairingStatus.BYE.value:
            wins += 1
            continue

        if not opponent:
            continue

        if p.status == PairingStatus.VALIDATED.value and p.result:
            if p.result == PairingResult.DRAW.value:
                draws += 1
            elif p.result == PairingResult.DOUBLE_FORFEIT.value:
                losses += 1
            elif (p.result in (PairingResult.WHITE_WINS.value, PairingResult.WHITE_WINS_FORFEIT.value) and is_white) or \
                 (p.result in (PairingResult.BLACK_WINS.value, PairingResult.BLACK_WINS_FORFEIT.value) and not is_white):
                wins += 1
            else:
                losses += 1

        history.append(MyGameHistory(
            round_number=p.round.round_number,
            opponent_name=opponent.name,
            opponent_lichess=opponent.lichess_username,
            opponent_rating=opponent.lichess_rating,
            color=color,
            result=p.result,
            status=p.status,
            is_otb=p.is_otb,
            game_url=p.game_url,
        ))

    player_out = PlayerOut.model_validate(player)
    player_out.score = player.score

    return PlayerTournamentCard(
        player=player_out,
        score=player.score,
        wins=wins,
        draws=draws,
        losses=losses,
        history=history,
    )
