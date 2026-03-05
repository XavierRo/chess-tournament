from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import Player
from app.schemas import PlayerOut
from app.auth import get_optional_player

router = APIRouter(prefix="/players", tags=["players"])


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
