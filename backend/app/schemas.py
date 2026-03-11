from pydantic import BaseModel, EmailStr
from typing import Optional
from datetime import datetime


# ── Players ──

class PlayerBase(BaseModel):
    name: str
    lichess_username: str
    email: Optional[str] = None


class PlayerCreate(PlayerBase):
    pass


class PlayerUpdate(BaseModel):
    name: Optional[str] = None
    lichess_username: Optional[str] = None
    email: Optional[str] = None


class PlayerOut(PlayerBase):
    id: int
    lichess_rating: int
    is_active: bool
    joined_at: datetime
    score: float = 0.0

    class Config:
        from_attributes = True


class PlayerCSVRow(BaseModel):
    name: str
    lichess_username: str
    email: Optional[str] = None


# ── Rounds ──

class RoundBase(BaseModel):
    round_number: int
    pairings_date: Optional[str] = None
    deadline_date: Optional[str] = None
    results_date: Optional[str] = None


class RoundCreate(RoundBase):
    pass


class RoundOut(RoundBase):
    id: int
    status: str
    pairings: list["PairingOut"] = []

    class Config:
        from_attributes = True


# ── Pairings ──

class PairingOut(BaseModel):
    id: int
    board_number: int
    white_player: PlayerOut
    black_player: Optional[PlayerOut] = None
    result: Optional[str] = None
    status: str
    is_otb: bool
    game_url: Optional[str] = None
    submitted_by: Optional[str] = None
    submitted_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class ResultSubmit(BaseModel):
    result: str  # "1-0", "0-1", "½-½"
    is_otb: bool = False
    game_url: Optional[str] = None


class AdminResultSubmit(ResultSubmit):
    pairing_id: int


# ── Auth ──

class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    player: PlayerOut
    is_team_member: bool = False


class LichessUser(BaseModel):
    id: str
    username: str
    perfs: Optional[dict] = None


# ── Tournament stats ──

class TournamentStats(BaseModel):
    total_players: int
    active_players: int
    current_round: Optional[int] = None
    total_rounds: int
    games_played: int
    pending_validations: int


# ── My tournament ──

class MyGameHistory(BaseModel):
    round_number: int
    opponent_name: str
    opponent_lichess: str
    opponent_rating: int
    color: str  # "white" or "black"
    result: Optional[str] = None
    status: str
    is_otb: bool
    game_url: Optional[str] = None


class MyTournament(BaseModel):
    player: PlayerOut
    score: float
    wins: int
    draws: int
    losses: int
    whites_count: int
    blacks_count: int
    current_pairing: Optional[PairingOut] = None
    history: list[MyGameHistory] = []


# ── Standings ──

class StandingRow(BaseModel):
    rank: int
    player: PlayerOut
    score: float
    wins: int
    draws: int
    losses: int
    buchholz: float
    performance: int
    games_played: int


class StandingsOut(BaseModel):
    visible: bool
    standings: list[StandingRow] = []


# ── Settings ──

class TournamentSettingsOut(BaseModel):
    show_standings: bool

    class Config:
        from_attributes = True
