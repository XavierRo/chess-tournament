import csv
import io
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Body
from sqlalchemy.orm import Session, joinedload
from datetime import datetime, timezone
from typing import Optional

from app.database import get_db
from app.models import Player, Round, Pairing, PairingStatus, PairingResult, RoundStatus, TournamentSettings
from app.schemas import (
    PlayerCreate, PlayerUpdate, PlayerOut, RoundCreate, RoundOut,
    AdminResultSubmit, PairingOut, TournamentSettingsOut,
)
from app.auth import require_admin
from app.swiss import generate_pairings
from app.lichess import (
    get_lichess_user, extract_rating,
    get_games_between, determine_result_from_game,
)
from app.pairing_validator import validate_round
router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin)])


# ── Player management ──

@router.post("/players", response_model=PlayerOut)
async def add_player(data: PlayerCreate, db: Session = Depends(get_db)):
    """Add a single player to the tournament."""
    existing = db.query(Player).filter(
        Player.lichess_username.ilike(data.lichess_username)
    ).first()
    if existing:
        raise HTTPException(status_code=409, detail="Player already registered")

    # Fetch rating from Lichess
    rating = 1500
    profile = await get_lichess_user(data.lichess_username)
    if profile:
        rating = extract_rating(profile)

    player = Player(
        name=data.name,
        lichess_username=data.lichess_username,
        email=data.email,
        lichess_rating=rating,
    )
    db.add(player)
    db.commit()
    db.refresh(player)

    out = PlayerOut.model_validate(player)
    out.score = 0.0
    return out


@router.post("/players/import-csv")
async def import_players_csv(
    file: Optional[UploadFile] = File(None),
    csv_text: Optional[str] = Body(None),
    db: Session = Depends(get_db),
):
    """
    Import players from CSV.
    Format: name,lichess_username,email
    Accepts either a file upload or raw CSV text.
    """
    content = ""
    if file:
        raw = await file.read()
        content = raw.decode("utf-8")
    elif csv_text:
        content = csv_text
    else:
        raise HTTPException(status_code=400, detail="Provide either a CSV file or csv_text body")

    reader = csv.DictReader(io.StringIO(content))
    added = []
    errors = []

    for i, row in enumerate(reader, 1):
        name = row.get("name", row.get("nom", "")).strip()
        lichess = row.get("lichess_username", row.get("pseudo_lichess", "")).strip()
        email = row.get("email", "").strip() or None

        if not name or not lichess:
            errors.append(f"Row {i}: missing name or lichess_username")
            continue

        existing = db.query(Player).filter(
            Player.lichess_username.ilike(lichess)
        ).first()
        if existing:
            errors.append(f"Row {i}: {lichess} already registered")
            continue

        # Fetch rating
        rating = 1500
        try:
            profile = await get_lichess_user(lichess)
            if profile:
                rating = extract_rating(profile)
        except Exception:
            pass

        player = Player(
            name=name,
            lichess_username=lichess,
            email=email,
            lichess_rating=rating,
        )
        db.add(player)
        added.append(lichess)

    db.commit()
    return {
        "added": len(added),
        "added_players": added,
        "errors": errors,
    }


@router.patch("/players/{player_id}", response_model=PlayerOut)
async def update_player(player_id: int, data: PlayerUpdate, db: Session = Depends(get_db)):
    """Update a player's info (name, lichess_username, email)."""
    player = db.query(Player).filter(Player.id == player_id).first()
    if not player:
        raise HTTPException(status_code=404, detail="Player not found")

    if data.name is not None:
        player.name = data.name
    if data.email is not None:
        player.email = data.email
    if data.lichess_username is not None and data.lichess_username != player.lichess_username:
        # Check uniqueness
        existing = db.query(Player).filter(
            Player.lichess_username.ilike(data.lichess_username),
            Player.id != player_id,
        ).first()
        if existing:
            raise HTTPException(status_code=409, detail=f"Lichess username '{data.lichess_username}' already taken")
        player.lichess_username = data.lichess_username
        # Update rating from Lichess
        profile = await get_lichess_user(data.lichess_username)
        if profile:
            player.lichess_rating = extract_rating(profile)

    db.commit()
    db.refresh(player)
    out = PlayerOut.model_validate(player)
    out.score = player.score
    return out


@router.patch("/players/{player_id}/toggle-active", response_model=PlayerOut)
def toggle_player_active(player_id: int, db: Session = Depends(get_db)):
    """Toggle a player's active/absent status."""
    player = db.query(Player).filter(Player.id == player_id).first()
    if not player:
        raise HTTPException(status_code=404, detail="Player not found")
    player.is_active = not player.is_active
    db.commit()
    db.refresh(player)
    out = PlayerOut.model_validate(player)
    out.score = player.score
    return out


@router.delete("/players/{player_id}")
def delete_player(player_id: int, db: Session = Depends(get_db)):
    """Remove a player from the tournament."""
    player = db.query(Player).filter(Player.id == player_id).first()
    if not player:
        raise HTTPException(status_code=404, detail="Player not found")
    db.delete(player)
    db.commit()
    return {"message": f"Player {player.lichess_username} removed"}


# ── Round management ──

@router.post("/rounds", response_model=RoundOut)
def create_round(data: RoundCreate, db: Session = Depends(get_db)):
    """Create a new round (without generating pairings yet)."""
    existing = db.query(Round).filter(Round.round_number == data.round_number).first()
    if existing:
        raise HTTPException(status_code=409, detail="Round already exists")

    rnd = Round(
        round_number=data.round_number,
        pairings_date=data.pairings_date,
        deadline_date=data.deadline_date,
        results_date=data.results_date,
    )
    db.add(rnd)
    db.commit()
    db.refresh(rnd)
    return rnd


@router.post("/rounds/init-all")
def init_all_rounds(db: Session = Depends(get_db)):
    """Initialize all 7 rounds with the tournament calendar."""
    calendar = [
        (1, "13 mars", "25 mars", "26 mars"),
        (2, "27 mars", "8 avril", "9 avril"),
        (3, "10 avril", "22 avril", "23 avril"),
        (4, "24 avril", "6 mai", "7 mai"),
        (5, "8 mai", "20 mai", "21 mai"),
        (6, "22 mai", "3 juin", "4 juin"),
        (7, "5 juin", "17 juin", "18 juin"),
    ]
    created = []
    for num, pair_date, dead_date, res_date in calendar:
        existing = db.query(Round).filter(Round.round_number == num).first()
        if not existing:
            rnd = Round(
                round_number=num,
                pairings_date=pair_date,
                deadline_date=dead_date,
                results_date=res_date,
            )
            db.add(rnd)
            created.append(num)

    db.commit()
    return {"created_rounds": created}


@router.post("/rounds/{round_number}/generate-pairings")
def generate_round_pairings(round_number: int, db: Session = Depends(get_db)):
    """Generate Swiss pairings for a round."""
    rnd = db.query(Round).filter(Round.round_number == round_number).first()
    if not rnd:
        raise HTTPException(status_code=404, detail="Round not found")

    if rnd.pairings:
        raise HTTPException(status_code=400, detail="Pairings already exist for this round. Delete them first.")

    # Check previous round is done
    if round_number > 1:
        prev = db.query(Round).filter(Round.round_number == round_number - 1).first()
        if prev and prev.status != RoundStatus.DONE.value:
            raise HTTPException(
                status_code=400,
                detail=f"Previous round {round_number - 1} is not finished yet"
            )

    try:
        pairing_data = generate_pairings(db, round_number)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    for pd in pairing_data:
        pairing = Pairing(
            round_id=rnd.id,
            board_number=pd["board_number"],
            white_player_id=pd["white_player_id"],
            black_player_id=pd["black_player_id"],
            status=PairingStatus.BYE.value if pd["black_player_id"] is None else PairingStatus.PLAYING.value,
            result=PairingResult.BYE.value if pd["black_player_id"] is None else None,
        )
        db.add(pairing)

    rnd.status = RoundStatus.ACTIVE.value
    db.commit()

    return {"message": f"Generated {len(pairing_data)} pairings for round {round_number}"}


@router.get("/rounds/{round_number}/validate-pairings")
def validate_round_pairings(round_number: int, db: Session = Depends(get_db)):
    """
    Vérifie qu'un appariement de ronde respecte les règles du système suisse.
    Retourne {valid, issues, stats}.
    """
    rnd = db.query(Round).filter(Round.round_number == round_number).first()
    if not rnd:
        raise HTTPException(status_code=404, detail="Round not found")

    result = validate_round(db, round_number)
    return result.to_dict()

@router.delete("/rounds/{round_number}/pairings")
def delete_round_pairings(round_number: int, db: Session = Depends(get_db)):
    """Delete all pairings for a round (to regenerate)."""
    rnd = db.query(Round).filter(Round.round_number == round_number).first()
    if not rnd:
        raise HTTPException(status_code=404, detail="Round not found")

    db.query(Pairing).filter(Pairing.round_id == rnd.id).delete()
    rnd.status = RoundStatus.UPCOMING.value
    db.commit()
    return {"message": f"Deleted pairings for round {round_number}"}


@router.post("/rounds/{round_number}/close")
def close_round(round_number: int, db: Session = Depends(get_db)):
    """Mark a round as done. All pairings must be validated."""
    rnd = db.query(Round).filter(Round.round_number == round_number).first()
    if not rnd:
        raise HTTPException(status_code=404, detail="Round not found")

    unfinished = [
        p for p in rnd.pairings
        if p.status not in (PairingStatus.VALIDATED.value, PairingStatus.BYE.value)
    ]
    if unfinished:
        raise HTTPException(
            status_code=400,
            detail=f"{len(unfinished)} pairing(s) not yet validated"
        )

    rnd.status = RoundStatus.DONE.value
    db.commit()
    return {"message": f"Round {round_number} closed"}


# ── Result validation ──

@router.get("/pending-results", response_model=list[PairingOut])
def list_pending_results(db: Session = Depends(get_db)):
    """List all pairings with pending results."""
    pairings = (
        db.query(Pairing)
        .options(
            joinedload(Pairing.white_player),
            joinedload(Pairing.black_player),
        )
        .filter(Pairing.status == PairingStatus.PENDING.value)
        .all()
    )
    return pairings


@router.post("/pairings/{pairing_id}/validate")
def validate_result(pairing_id: int, db: Session = Depends(get_db)):
    """Validate a submitted result."""
    pairing = db.query(Pairing).filter(Pairing.id == pairing_id).first()
    if not pairing:
        raise HTTPException(status_code=404, detail="Pairing not found")
    if pairing.status != PairingStatus.PENDING.value:
        raise HTTPException(status_code=400, detail="Pairing is not pending validation")

    pairing.status = PairingStatus.VALIDATED.value
    pairing.validated_at = datetime.now(timezone.utc)
    db.commit()
    return {"message": "Result validated"}


@router.post("/pairings/{pairing_id}/reject")
def reject_result(pairing_id: int, db: Session = Depends(get_db)):
    """Reject a submitted result, reset to playing."""
    pairing = db.query(Pairing).filter(Pairing.id == pairing_id).first()
    if not pairing:
        raise HTTPException(status_code=404, detail="Pairing not found")

    pairing.result = None
    pairing.status = PairingStatus.PLAYING.value
    pairing.submitted_by = None
    pairing.submitted_at = None
    pairing.game_url = None
    pairing.is_otb = False
    db.commit()
    return {"message": "Result rejected, pairing reset"}


@router.post("/pairings/admin-result")
def admin_submit_result(data: AdminResultSubmit, db: Session = Depends(get_db)):
    """Admin directly sets a pairing result (override/manual entry)."""
    pairing = db.query(Pairing).filter(Pairing.id == data.pairing_id).first()
    if not pairing:
        raise HTTPException(status_code=404, detail="Pairing not found")

    valid_results = ["1-0", "0-1", "½-½", "1-0 F", "0-1 F", "0-0 F"]
    if data.result not in valid_results:
        raise HTTPException(status_code=400, detail=f"Invalid result. Must be one of: {valid_results}")

    pairing.result = data.result
    pairing.is_otb = data.is_otb
    pairing.game_url = data.game_url
    pairing.status = PairingStatus.VALIDATED.value
    pairing.submitted_by = "admin"
    pairing.submitted_at = datetime.now(timezone.utc)
    pairing.validated_at = datetime.now(timezone.utc)
    db.commit()
    return {"message": "Result set by admin"}


# ── Lichess import ──

@router.post("/rounds/{round_number}/import-lichess")
async def import_lichess_results(round_number: int, db: Session = Depends(get_db)):
    """
    Try to find Lichess games for all unresolved pairings in this round.
    Automatically sets results as pending for admin validation.
    """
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

    found = []
    not_found = []

    for pairing in rnd.pairings:
        if pairing.status != PairingStatus.PLAYING.value:
            continue
        if not pairing.black_player:
            continue

        white_user = pairing.white_player.lichess_username
        black_user = pairing.black_player.lichess_username

        try:
            games = await get_games_between(white_user, black_user)
        except Exception:
            not_found.append(f"{white_user} vs {black_user}")
            continue

        if not games:
            not_found.append(f"{white_user} vs {black_user}")
            continue

        # Take the most recent game
        game = games[0]
        result = determine_result_from_game(game, white_user)

        if result:
            game_id = game.get("id", "")
            pairing.result = result
            pairing.status = PairingStatus.PENDING.value
            pairing.is_otb = False
            pairing.game_url = f"https://lichess.org/{game_id}" if game_id else None
            pairing.submitted_by = "lichess-import"
            pairing.submitted_at = datetime.now(timezone.utc)
            found.append(f"{white_user} vs {black_user}: {result}")
        else:
            not_found.append(f"{white_user} vs {black_user}")

    db.commit()
    return {
        "found": len(found),
        "details": found,
        "not_found": len(not_found),
        "missing": not_found,
    }


# ── Settings ──

@router.post("/settings/toggle-standings", response_model=TournamentSettingsOut)
def toggle_standings(db: Session = Depends(get_db)):
    """Toggle standings visibility for players."""
    s = db.query(TournamentSettings).first()
    if not s:
        s = TournamentSettings(id=1, show_standings=True)
        db.add(s)
    else:
        s.show_standings = not s.show_standings
    db.commit()
    db.refresh(s)
    return s
