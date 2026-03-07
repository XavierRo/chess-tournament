from sqlalchemy import (
    Column, Integer, String, Float, Boolean, DateTime, ForeignKey, Enum, Text
)
from sqlalchemy.orm import relationship
from datetime import datetime, timezone
import enum
from app.database import Base


class PairingResult(str, enum.Enum):
    WHITE_WINS = "1-0"
    BLACK_WINS = "0-1"
    DRAW = "½-½"
    BYE = "bye"
    WHITE_WINS_FORFEIT = "1-0 F"
    BLACK_WINS_FORFEIT = "0-1 F"
    DOUBLE_FORFEIT = "0-0 F"


class PairingStatus(str, enum.Enum):
    PLAYING = "playing"
    PENDING = "pending"   # result submitted, waiting admin validation
    VALIDATED = "validated"
    BYE = "bye"


class RoundStatus(str, enum.Enum):
    UPCOMING = "upcoming"
    ACTIVE = "active"
    DONE = "done"


class Player(Base):
    __tablename__ = "players"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    lichess_username = Column(String(100), unique=True, nullable=False, index=True)
    email = Column(String(200), nullable=True)
    lichess_rating = Column(Integer, default=1500)
    is_active = Column(Boolean, default=True)
    joined_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    # Relationships
    white_pairings = relationship("Pairing", foreign_keys="Pairing.white_player_id", back_populates="white_player")
    black_pairings = relationship("Pairing", foreign_keys="Pairing.black_player_id", back_populates="black_player")

    @property
    def score(self):
        """Calculate total score across all validated pairings."""
        total = 0.0
        for p in self.white_pairings:
            if p.status == PairingStatus.VALIDATED:
                if p.result in (PairingResult.WHITE_WINS, PairingResult.WHITE_WINS_FORFEIT):
                    total += 1.0
                elif p.result == PairingResult.DRAW:
                    total += 0.5
                # DOUBLE_FORFEIT = 0 points for both
            elif p.status == PairingStatus.BYE:
                total += 1.0
        for p in self.black_pairings:
            if p.status == PairingStatus.VALIDATED:
                if p.result in (PairingResult.BLACK_WINS, PairingResult.BLACK_WINS_FORFEIT):
                    total += 1.0
                elif p.result == PairingResult.DRAW:
                    total += 0.5
        return total

    def get_opponents(self):
        """Return set of opponent IDs this player has faced."""
        opponents = set()
        for p in self.white_pairings:
            if p.black_player_id and p.status != PairingStatus.BYE:
                opponents.add(p.black_player_id)
        for p in self.black_pairings:
            if p.white_player_id:
                opponents.add(p.white_player_id)
        return opponents

    def get_color_history(self):
        """Return list of colors played: 'w' or 'b'."""
        history = []
        all_pairings = []
        for p in self.white_pairings:
            if p.status != PairingStatus.BYE:
                all_pairings.append((p.round.round_number, "w"))
        for p in self.black_pairings:
            all_pairings.append((p.round.round_number, "b"))
        all_pairings.sort(key=lambda x: x[0])
        return [c for _, c in all_pairings]

    def had_bye(self):
        """Check if player already had a bye."""
        return any(p.status == PairingStatus.BYE for p in self.white_pairings)


class Round(Base):
    __tablename__ = "rounds"

    id = Column(Integer, primary_key=True, index=True)
    round_number = Column(Integer, unique=True, nullable=False)
    status = Column(String(20), default=RoundStatus.UPCOMING.value)
    pairings_date = Column(String(20), nullable=True)
    deadline_date = Column(String(20), nullable=True)
    results_date = Column(String(20), nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    # Relationships
    pairings = relationship("Pairing", back_populates="round", cascade="all, delete-orphan")


class Pairing(Base):
    __tablename__ = "pairings"

    id = Column(Integer, primary_key=True, index=True)
    round_id = Column(Integer, ForeignKey("rounds.id"), nullable=False)
    board_number = Column(Integer, nullable=False)
    white_player_id = Column(Integer, ForeignKey("players.id"), nullable=False)
    black_player_id = Column(Integer, ForeignKey("players.id"), nullable=True)  # null = bye

    result = Column(String(10), nullable=True)
    status = Column(String(20), default=PairingStatus.PLAYING.value)
    is_otb = Column(Boolean, default=False)
    game_url = Column(String(500), nullable=True)
    submitted_by = Column(String(100), nullable=True)  # lichess username of submitter
    submitted_at = Column(DateTime, nullable=True)
    validated_at = Column(DateTime, nullable=True)

    # Relationships
    round = relationship("Round", back_populates="pairings")
    white_player = relationship("Player", foreign_keys=[white_player_id], back_populates="white_pairings")
    black_player = relationship("Player", foreign_keys=[black_player_id], back_populates="black_pairings")


class TournamentSettings(Base):
    __tablename__ = "tournament_settings"

    id = Column(Integer, primary_key=True, default=1)
    show_standings = Column(Boolean, default=False)

