"""
Fixtures pytest partagées.

On utilise une base SQLite en mémoire pour chaque test (rapide, isolé).
Les fixtures construisent des Player, Round, Pairing via les vrais modèles
SQLAlchemy, ce qui garantit qu'on teste contre le vrai schéma.
"""

from datetime import datetime, timezone
from typing import List, Optional

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session

from app.database import Base
from app.models import (
    Pairing,
    PairingResult,
    PairingStatus,
    Player,
    Round,
    RoundStatus,
)


# ── DB en mémoire pour les tests ─────────────────────────────────────────


@pytest.fixture
def db() -> Session:
    """SQLite en mémoire, schéma recréé à chaque test."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    Session_ = sessionmaker(bind=engine)
    session = Session_()
    try:
        yield session
    finally:
        session.close()


# ── Helpers pour construire des données de test ──────────────────────────


def make_player(
    db: Session,
    name: str,
    rating: int = 1500,
    is_active: bool = True,
    lichess: Optional[str] = None,
) -> Player:
    """Crée et persiste un joueur."""
    p = Player(
        name=name,
        lichess_username=lichess or name.lower().replace(" ", "_"),
        lichess_rating=rating,
        is_active=is_active,
        joined_at=datetime.now(timezone.utc),
    )
    db.add(p)
    db.commit()
    db.refresh(p)
    return p


def make_round(
    db: Session,
    round_number: int,
    status: RoundStatus = RoundStatus.UPCOMING,
) -> Round:
    """Crée et persiste une ronde."""
    r = Round(round_number=round_number, status=status.value)
    db.add(r)
    db.commit()
    db.refresh(r)
    return r


def make_pairing(
    db: Session,
    rnd: Round,
    board: int,
    white: Player,
    black: Optional[Player] = None,
    result: Optional[PairingResult] = None,
    status: Optional[PairingStatus] = None,
) -> Pairing:
    """Crée et persiste un appariement.

    - Si `black` est None, c'est un bye (statut auto = BYE).
    - Si un `result` est passé, le statut auto = VALIDATED.
    """
    if status is None:
        if black is None:
            status = PairingStatus.BYE
        elif result is not None:
            status = PairingStatus.VALIDATED
        else:
            status = PairingStatus.PLAYING

    p = Pairing(
        round_id=rnd.id,
        board_number=board,
        white_player_id=white.id,
        black_player_id=black.id if black else None,
        result=result.value if result else None,
        status=status.value,
    )
    db.add(p)
    db.commit()
    db.refresh(p)
    return p


# ── Fixtures de scénarios courants ───────────────────────────────────────


@pytest.fixture
def four_players(db: Session) -> List[Player]:
    """4 joueurs avec ratings 2000, 1800, 1600, 1400."""
    return [
        make_player(db, "Alice", 2000),
        make_player(db, "Bob", 1800),
        make_player(db, "Carol", 1600),
        make_player(db, "Dave", 1400),
    ]


@pytest.fixture
def six_players(db: Session) -> List[Player]:
    """6 joueurs, ratings dégressifs."""
    return [
        make_player(db, "P1", 2000),
        make_player(db, "P2", 1900),
        make_player(db, "P3", 1800),
        make_player(db, "P4", 1700),
        make_player(db, "P5", 1600),
        make_player(db, "P6", 1500),
    ]


@pytest.fixture
def twenty_players(db: Session) -> List[Player]:
    """20 joueurs, ratings de 2000 à 1050 par pas de 50."""
    return [
        make_player(db, f"P{i:02d}", 2000 - i * 50)
        for i in range(20)
    ]
