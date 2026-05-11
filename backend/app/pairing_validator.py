"""
Pairing validator — vérifie qu'un appariement de ronde respecte les règles
du système suisse.

Ce module est volontairement séparé de l'algorithme d'appariement (`swiss.py`)
pour pouvoir servir de filet de sécurité : on peut valider un appariement
généré par l'algo, mais aussi un appariement modifié à la main, ou un import.

La logique est pure : pas d'appel direct à la BDD. On reçoit les objets
SQLAlchemy déjà chargés, et on renvoie une structure de résultat.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import List, Optional, Set, Tuple

from sqlalchemy.orm import Session, joinedload

from app.models import Pairing, PairingStatus, Player, Round


# ── Constantes de validation ──────────────────────────────────────────────

# Score attribué pour un bye. À terme, à charger depuis TournamentSettings.
# Pour l'instant en dur, conforme au comportement actuel de Player.score.
BYE_POINTS = 1.0

# Nombre maximum de couleurs identiques consécutives toléré (règle FIDE).
MAX_COLOR_STREAK = 2

# Au-delà de cet écart de score, on émet un warning (paire entre groupes
# de score très éloignés — peut arriver lors des float-downs, mais à surveiller).
SCORE_DIFF_WARNING_THRESHOLD = 1.0


# ── Types de résultat ─────────────────────────────────────────────────────


class IssueSeverity(str, Enum):
    ERROR = "error"
    WARNING = "warning"


class IssueType(str, Enum):
    # Erreurs — bloquent la publication de la ronde
    REMATCH = "rematch"
    DUPLICATE_BYE = "duplicate_bye"
    INACTIVE_PLAYER = "inactive_player"
    PLAYER_MISSING = "player_missing"
    PLAYER_DUPLICATED = "player_duplicated"
    INVALID_BYE = "invalid_bye"  # bye attribué à un joueur en Noir, etc.

    # Avertissements — à examiner mais non bloquants
    COLOR_STREAK = "color_streak"
    SCORE_DIFF = "score_diff"
    COLOR_IMBALANCE = "color_imbalance"  # écart blanc/noir > 2


@dataclass
class Issue:
    severity: IssueSeverity
    type: IssueType
    detail: str
    board: Optional[int] = None
    player_ids: List[int] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "severity": self.severity.value,
            "type": self.type.value,
            "detail": self.detail,
            "board": self.board,
            "player_ids": self.player_ids,
        }


@dataclass
class ValidationStats:
    n_pairings: int = 0  # paires normales (sans bye)
    n_byes: int = 0
    max_color_streak: int = 0
    n_rematches: int = 0
    n_color_violations: int = 0

    def to_dict(self) -> dict:
        return {
            "n_pairings": self.n_pairings,
            "n_byes": self.n_byes,
            "max_color_streak": self.max_color_streak,
            "n_rematches": self.n_rematches,
            "n_color_violations": self.n_color_violations,
        }


@dataclass
class ValidationResult:
    valid: bool
    issues: List[Issue] = field(default_factory=list)
    stats: ValidationStats = field(default_factory=ValidationStats)

    @property
    def errors(self) -> List[Issue]:
        return [i for i in self.issues if i.severity == IssueSeverity.ERROR]

    @property
    def warnings(self) -> List[Issue]:
        return [i for i in self.issues if i.severity == IssueSeverity.WARNING]

    def to_dict(self) -> dict:
        return {
            "valid": self.valid,
            "issues": [i.to_dict() for i in self.issues],
            "stats": self.stats.to_dict(),
        }


# ── Validation : fonction principale ──────────────────────────────────────


def validate_pairings(
    pairings: List[Pairing],
    previous_pairings: List[Pairing],
    active_players: List[Player],
) -> ValidationResult:
    """
    Valide un appariement de ronde.

    Args:
        pairings: les appariements de la ronde à vérifier.
        previous_pairings: tous les appariements des rondes précédentes
            (sert à détecter les rematches et byes répétés).
        active_players: la liste des joueurs actifs censés être appariés
            (sert à détecter les joueurs manquants ou inactifs présents).

    Returns:
        Un ValidationResult avec liste d'issues et statistiques.
    """
    issues: List[Issue] = []
    stats = ValidationStats()

    # ── 1. Construction des index ────────────────────────────────────────

    # Historique des affrontements : {frozenset({id1, id2}): [round_numbers]}
    past_matchups: dict = {}
    past_byes: dict = {}  # {player_id: [round_numbers]}

    for p in previous_pairings:
        if p.status == PairingStatus.BYE.value or p.black_player_id is None:
            if p.white_player_id is not None:
                past_byes.setdefault(p.white_player_id, []).append(
                    p.round.round_number if p.round else -1
                )
            continue
        key = frozenset((p.white_player_id, p.black_player_id))
        past_matchups.setdefault(key, []).append(
            p.round.round_number if p.round else -1
        )

    # Historique des couleurs pour anticiper le streak APRÈS la nouvelle ronde
    # On reconstruit l'historique de chaque joueur à partir des rondes
    # précédentes (en triant par round_number).
    color_history: dict = {}  # {player_id: [('w'|'b', round_number), ...]}
    for p in previous_pairings:
        if p.status == PairingStatus.BYE.value or p.black_player_id is None:
            continue
        rnum = p.round.round_number if p.round else 0
        if p.white_player_id:
            color_history.setdefault(p.white_player_id, []).append(("w", rnum))
        if p.black_player_id:
            color_history.setdefault(p.black_player_id, []).append(("b", rnum))

    for pid in color_history:
        color_history[pid].sort(key=lambda x: x[1])

    def get_color_streak(pid: int) -> Tuple[int, str]:
        """Retourne (longueur du streak final, couleur du streak)."""
        hist = [c for c, _ in color_history.get(pid, [])]
        if not hist:
            return 0, ""
        last = hist[-1]
        streak = 1
        for c in reversed(hist[:-1]):
            if c == last:
                streak += 1
            else:
                break
        return streak, last

    # Index des joueurs apparus dans la ronde
    seen_players: dict = {}  # {player_id: [board_numbers]}
    active_player_ids: Set[int] = {p.id for p in active_players}
    active_player_by_id: dict = {p.id: p for p in active_players}

    # ── 2. Parcours des appariements ─────────────────────────────────────

    for pairing in pairings:
        wid = pairing.white_player_id
        bid = pairing.black_player_id
        board = pairing.board_number

        is_bye = (pairing.status == PairingStatus.BYE.value or bid is None)

        # Comptage doublons joueurs
        if wid is not None:
            seen_players.setdefault(wid, []).append(board)
        if bid is not None:
            seen_players.setdefault(bid, []).append(board)

        if is_bye:
            stats.n_byes += 1

            # Bye sur un joueur inactif ?
            if wid not in active_player_ids:
                issues.append(Issue(
                    severity=IssueSeverity.ERROR,
                    type=IssueType.INACTIVE_PLAYER,
                    board=board,
                    player_ids=[wid] if wid else [],
                    detail=f"Bye attribué à un joueur non actif (id={wid})",
                ))

            # Bye dupliqué (le joueur a déjà eu un bye) ?
            if wid in past_byes:
                rounds_str = ", ".join(str(r) for r in past_byes[wid])
                player_name = (active_player_by_id[wid].name
                               if wid in active_player_by_id else f"id={wid}")
                issues.append(Issue(
                    severity=IssueSeverity.ERROR,
                    type=IssueType.DUPLICATE_BYE,
                    board=board,
                    player_ids=[wid],
                    detail=(f"{player_name} a déjà reçu un bye "
                            f"(ronde(s) {rounds_str})"),
                ))

            # Format attendu pour un bye : white_player_id non null, black null
            if wid is None:
                issues.append(Issue(
                    severity=IssueSeverity.ERROR,
                    type=IssueType.INVALID_BYE,
                    board=board,
                    detail="Bye sans joueur attribué (white_player_id null)",
                ))

            continue

        # ── Appariement normal ────────────────────────────────────────

        stats.n_pairings += 1

        # Joueurs actifs ?
        if wid not in active_player_ids:
            issues.append(Issue(
                severity=IssueSeverity.ERROR,
                type=IssueType.INACTIVE_PLAYER,
                board=board,
                player_ids=[wid] if wid else [],
                detail=f"Joueur Blanc non actif (id={wid})",
            ))
        if bid not in active_player_ids:
            issues.append(Issue(
                severity=IssueSeverity.ERROR,
                type=IssueType.INACTIVE_PLAYER,
                board=board,
                player_ids=[bid] if bid else [],
                detail=f"Joueur Noir non actif (id={bid})",
            ))

        # Rematch ?
        key = frozenset((wid, bid))
        if key in past_matchups:
            rounds_str = ", ".join(str(r) for r in past_matchups[key])
            wname = (active_player_by_id[wid].name
                     if wid in active_player_by_id else f"id={wid}")
            bname = (active_player_by_id[bid].name
                     if bid in active_player_by_id else f"id={bid}")
            stats.n_rematches += 1
            issues.append(Issue(
                severity=IssueSeverity.ERROR,
                type=IssueType.REMATCH,
                board=board,
                player_ids=[wid, bid],
                detail=(f"{wname} vs {bname} ont déjà joué "
                        f"(ronde(s) {rounds_str})"),
            ))

        # Streak de couleurs : qu'est-ce que ça donnerait après cette ronde ?
        for pid, new_color in ((wid, "w"), (bid, "b")):
            if pid is None:
                continue
            streak_before, last_color = get_color_streak(pid)
            if last_color == new_color:
                new_streak = streak_before + 1
            else:
                new_streak = 1
            stats.max_color_streak = max(stats.max_color_streak, new_streak)

            if new_streak > MAX_COLOR_STREAK:
                player_name = (active_player_by_id[pid].name
                               if pid in active_player_by_id else f"id={pid}")
                color_label = "Blanc" if new_color == "w" else "Noir"
                stats.n_color_violations += 1
                issues.append(Issue(
                    severity=IssueSeverity.WARNING,
                    type=IssueType.COLOR_STREAK,
                    board=board,
                    player_ids=[pid],
                    detail=(f"{player_name} aurait {new_streak} fois "
                            f"{color_label} d'affilée"),
                ))

        # Écart de score entre les deux joueurs (warning)
        if wid in active_player_by_id and bid in active_player_by_id:
            ws = active_player_by_id[wid].score
            bs = active_player_by_id[bid].score
            diff = abs(ws - bs)
            if diff > SCORE_DIFF_WARNING_THRESHOLD:
                issues.append(Issue(
                    severity=IssueSeverity.WARNING,
                    type=IssueType.SCORE_DIFF,
                    board=board,
                    player_ids=[wid, bid],
                    detail=(f"Écart de score {diff:.1f} pts "
                            f"({active_player_by_id[wid].name}={ws:.1f} vs "
                            f"{active_player_by_id[bid].name}={bs:.1f})"),
                ))

    # ── 3. Vérifications globales ────────────────────────────────────────

    # Joueurs présents plusieurs fois dans la ronde ?
    for pid, boards in seen_players.items():
        if len(boards) > 1:
            player_name = (active_player_by_id[pid].name
                           if pid in active_player_by_id else f"id={pid}")
            issues.append(Issue(
                severity=IssueSeverity.ERROR,
                type=IssueType.PLAYER_DUPLICATED,
                player_ids=[pid],
                detail=(f"{player_name} apparaît sur plusieurs échiquiers : "
                        f"{boards}"),
            ))

    # Joueurs actifs absents de la ronde ?
    missing_ids = active_player_ids - set(seen_players.keys())
    for pid in missing_ids:
        player_name = active_player_by_id[pid].name
        issues.append(Issue(
            severity=IssueSeverity.ERROR,
            type=IssueType.PLAYER_MISSING,
            player_ids=[pid],
            detail=f"{player_name} (actif) n'apparaît dans aucun appariement",
        ))

    # ── 4. Verdict ────────────────────────────────────────────────────────

    has_errors = any(i.severity == IssueSeverity.ERROR for i in issues)
    return ValidationResult(
        valid=not has_errors,
        issues=issues,
        stats=stats,
    )


# ── Helper haut niveau : prend juste un round_number ──────────────────────


def validate_round(db: Session, round_number: int) -> ValidationResult:
    """
    Charge depuis la BDD et valide la ronde indiquée.
    Helper destiné aux endpoints HTTP et aux scripts.
    """
    target_round = (
        db.query(Round)
        .filter(Round.round_number == round_number)
        .first()
    )
    if not target_round:
        return ValidationResult(
            valid=False,
            issues=[Issue(
                severity=IssueSeverity.ERROR,
                type=IssueType.PLAYER_MISSING,  # type générique faute de mieux
                detail=f"Ronde {round_number} introuvable",
            )],
        )

    pairings = (
        db.query(Pairing)
        .options(joinedload(Pairing.white_player),
                 joinedload(Pairing.black_player))
        .filter(Pairing.round_id == target_round.id)
        .order_by(Pairing.board_number)
        .all()
    )

    previous = (
        db.query(Pairing)
        .options(joinedload(Pairing.round))
        .join(Round)
        .filter(Round.round_number < round_number)
        .all()
    )

    active_players = (
        db.query(Player)
        .filter(Player.is_active == True)  # noqa: E712
        .all()
    )

    return validate_pairings(pairings, previous, active_players)
