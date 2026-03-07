from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session, joinedload
from datetime import datetime, timezone
from app.database import get_db
from app.models import Player, Round, Pairing, PairingStatus, PairingResult, RoundStatus, TournamentSettings
from app.schemas import (
    RoundOut, PairingOut, ResultSubmit, TournamentStats,
    MyTournament, MyGameHistory, PlayerOut,
    StandingsOut, StandingRow, TournamentSettingsOut,
)
from app.auth import get_current_player

router = APIRouter(prefix="/rounds", tags=["rounds"])


@router.get("/", response_model=list[RoundOut])
def list_rounds(db: Session = Depends(get_db)):
    """List all rounds with their pairings."""
    rounds = (
        db.query(Round)
        .options(
            joinedload(Round.pairings)
            .joinedload(Pairing.white_player),
            joinedload(Round.pairings)
            .joinedload(Pairing.black_player),
        )
        .order_by(Round.round_number)
        .all()
    )
    return rounds


@router.get("/{round_number}", response_model=RoundOut)
def get_round(round_number: int, db: Session = Depends(get_db)):
    """Get a specific round with pairings."""
    rnd = (
        db.query(Round)
        .options(
            joinedload(Round.pairings)
            .joinedload(Pairing.white_player),
            joinedload(Round.pairings)
            .joinedload(Pairing.black_player),
        )
        .filter(Round.round_number == round_number)
        .first()
    )
    if not rnd:
        raise HTTPException(status_code=404, detail="Round not found")
    return rnd


@router.post("/{round_number}/pairings/{pairing_id}/result")
def submit_result(
    round_number: int,
    pairing_id: int,
    data: ResultSubmit,
    db: Session = Depends(get_db),
    player: Player = Depends(get_current_player),
):
    """Submit a game result (by a player)."""
    pairing = (
        db.query(Pairing)
        .join(Round)
        .filter(Round.round_number == round_number, Pairing.id == pairing_id)
        .first()
    )
    if not pairing:
        raise HTTPException(status_code=404, detail="Pairing not found")

    # Check the player is part of this pairing
    if player.id != pairing.white_player_id and player.id != pairing.black_player_id:
        raise HTTPException(status_code=403, detail="You are not part of this pairing")

    # Check pairing is still open
    if pairing.status not in (PairingStatus.PLAYING.value, PairingStatus.PENDING.value):
        raise HTTPException(status_code=400, detail="Result already validated")

    # Validate result value
    valid_results = ["1-0", "0-1", "½-½"]
    if data.result not in valid_results:
        raise HTTPException(status_code=400, detail=f"Invalid result. Must be one of: {valid_results}")

    pairing.result = data.result
    pairing.status = PairingStatus.PENDING.value
    pairing.is_otb = data.is_otb
    pairing.game_url = data.game_url
    pairing.submitted_by = player.lichess_username
    pairing.submitted_at = datetime.now(timezone.utc)

    db.commit()
    return {"message": "Result submitted, pending admin validation"}


@router.get("/stats/tournament", response_model=TournamentStats)
def get_tournament_stats(db: Session = Depends(get_db)):
    """Get tournament-wide statistics."""
    total_players = db.query(Player).count()
    active_players = db.query(Player).filter(Player.is_active == True).count()

    current_round_obj = (
        db.query(Round)
        .filter(Round.status == RoundStatus.ACTIVE.value)
        .first()
    )
    current_round = current_round_obj.round_number if current_round_obj else None
    total_rounds = db.query(Round).count()
    if total_rounds == 0:
        total_rounds = 7  # default

    games_played = (
        db.query(Pairing)
        .filter(Pairing.status == PairingStatus.VALIDATED.value)
        .count()
    )
    pending = (
        db.query(Pairing)
        .filter(Pairing.status == PairingStatus.PENDING.value)
        .count()
    )

    return TournamentStats(
        total_players=total_players,
        active_players=active_players,
        current_round=current_round,
        total_rounds=total_rounds,
        games_played=games_played,
        pending_validations=pending,
    )


@router.get("/my/tournament", response_model=MyTournament)
def get_my_tournament(
    db: Session = Depends(get_db),
    player: Player = Depends(get_current_player),
):
    """Get the current player's tournament overview."""
    # Calculate stats
    wins = 0
    draws = 0
    losses = 0
    whites = 0
    blacks = 0
    history: list[MyGameHistory] = []
    current_pairing = None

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
            whites += 1
            opponent = p.black_player
        else:
            blacks += 1
            opponent = p.white_player

        # Skip bye pairings for history
        if p.status == PairingStatus.BYE.value:
            wins += 1  # bye = 1 point
            continue

        if not opponent:
            continue

        # Count results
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

        # Current pairing (active round, still playing)
        if p.round.status == RoundStatus.ACTIVE.value and p.status == PairingStatus.PLAYING.value:
            current_pairing = p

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

    return MyTournament(
        player=player_out,
        score=player.score,
        wins=wins,
        draws=draws,
        losses=losses,
        whites_count=whites,
        blacks_count=blacks,
        current_pairing=current_pairing,
        history=history,
    )


@router.get("/settings/tournament", response_model=TournamentSettingsOut)
def get_tournament_settings(db: Session = Depends(get_db)):
    """Get tournament display settings."""
    s = db.query(TournamentSettings).first()
    if not s:
        s = TournamentSettings(id=1, show_standings=False)
        db.add(s)
        db.commit()
        db.refresh(s)
    return s


@router.get("/standings/all", response_model=StandingsOut)
def get_standings(db: Session = Depends(get_db)):
    """
    Compute full standings with Buchholz and performance.
    Returns empty if admin has not enabled standings visibility.
    """
    # Check visibility
    settings_row = db.query(TournamentSettings).first()
    if not settings_row:
        settings_row = TournamentSettings(id=1, show_standings=False)
        db.add(settings_row)
        db.commit()

    if not settings_row.show_standings:
        return StandingsOut(visible=False, standings=[])

    # Load all players and validated pairings
    all_players = db.query(Player).filter(Player.is_active == True).all()
    all_pairings = (
        db.query(Pairing)
        .filter(Pairing.status.in_([PairingStatus.VALIDATED.value, PairingStatus.BYE.value]))
        .all()
    )

    # Build lookup: player_id -> {score, opponents_ids, wins, draws, losses, opp_ratings, games}
    player_data = {}
    for p in all_players:
        player_data[p.id] = {
            "player": p,
            "score": 0.0,
            "wins": 0,
            "draws": 0,
            "losses": 0,
            "opponent_ids": [],
            "opponent_ratings": [],  # for performance calc
            "games_played": 0,
        }

    for pairing in all_pairings:
        wid = pairing.white_player_id
        bid = pairing.black_player_id

        if pairing.status == PairingStatus.BYE.value:
            if wid in player_data:
                player_data[wid]["score"] += 1.0
                player_data[wid]["wins"] += 1
                player_data[wid]["games_played"] += 1
            continue

        if wid not in player_data or bid not in player_data:
            continue

        player_data[wid]["games_played"] += 1
        player_data[bid]["games_played"] += 1
        player_data[wid]["opponent_ids"].append(bid)
        player_data[bid]["opponent_ids"].append(wid)

        # Get opponent ratings for performance
        if bid in player_data:
            player_data[wid]["opponent_ratings"].append(player_data[bid]["player"].lichess_rating)
        if wid in player_data:
            player_data[bid]["opponent_ratings"].append(player_data[wid]["player"].lichess_rating)

        if pairing.result in (PairingResult.WHITE_WINS.value, PairingResult.WHITE_WINS_FORFEIT.value):
            player_data[wid]["score"] += 1.0
            player_data[wid]["wins"] += 1
            player_data[bid]["losses"] += 1
        elif pairing.result in (PairingResult.BLACK_WINS.value, PairingResult.BLACK_WINS_FORFEIT.value):
            player_data[bid]["score"] += 1.0
            player_data[bid]["wins"] += 1
            player_data[wid]["losses"] += 1
        elif pairing.result == PairingResult.DRAW.value:
            player_data[wid]["score"] += 0.5
            player_data[bid]["score"] += 0.5
            player_data[wid]["draws"] += 1
            player_data[bid]["draws"] += 1
        elif pairing.result == PairingResult.DOUBLE_FORFEIT.value:
            # 0-0 F : both lose, no points
            player_data[wid]["losses"] += 1
            player_data[bid]["losses"] += 1

    # Compute Buchholz: sum of opponents' scores
    for pid, data in player_data.items():
        buchholz = 0.0
        for opp_id in data["opponent_ids"]:
            if opp_id in player_data:
                buchholz += player_data[opp_id]["score"]
        data["buchholz"] = buchholz

    # Compute performance: avg opponent rating + bonus
    # Simplified: avg_opp_rating + 400 * (wins - losses) / games
    for pid, data in player_data.items():
        if data["opponent_ratings"] and data["games_played"] > 0:
            avg_opp = sum(data["opponent_ratings"]) / len(data["opponent_ratings"])
            perf = avg_opp + 400 * (data["wins"] - data["losses"]) / data["games_played"]
            data["performance"] = round(perf)
        else:
            data["performance"] = data["player"].lichess_rating

    # Sort: score desc, then buchholz desc, then wins desc, then rating desc
    sorted_players = sorted(
        player_data.values(),
        key=lambda d: (-d["score"], -d["buchholz"], -d["wins"], -d["player"].lichess_rating),
    )

    standings = []
    for rank, data in enumerate(sorted_players, 1):
        p = data["player"]
        player_out = PlayerOut.model_validate(p)
        player_out.score = data["score"]
        standings.append(StandingRow(
            rank=rank,
            player=player_out,
            score=data["score"],
            wins=data["wins"],
            draws=data["draws"],
            losses=data["losses"],
            buchholz=data["buchholz"],
            performance=data["performance"],
            games_played=data["games_played"],
        ))

    return StandingsOut(visible=True, standings=standings)
