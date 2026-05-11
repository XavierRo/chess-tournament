"""
Tests du validateur d'appariements.

On teste chaque type d'issue indépendamment, plus quelques scénarios
combinés. Les tests utilisent des fixtures et helpers définis dans
conftest.py.
"""

import pytest

from app.models import PairingResult, PairingStatus, RoundStatus
from app.pairing_validator import (
    IssueSeverity,
    IssueType,
    validate_pairings,
    validate_round,
)

from tests.conftest import make_pairing, make_player, make_round


# ── Cas nominal : tout est bon ───────────────────────────────────────────


def test_valid_round_no_issues(db, four_players):
    """4 joueurs, ronde 1, appariement top/bottom, sans historique."""
    alice, bob, carol, dave = four_players
    r1 = make_round(db, 1)
    make_pairing(db, r1, 1, alice, carol)
    make_pairing(db, r1, 2, bob, dave)

    result = validate_round(db, 1)

    assert result.valid is True
    assert result.errors == []
    assert result.stats.n_pairings == 2
    assert result.stats.n_byes == 0
    assert result.stats.n_rematches == 0


def test_valid_round_with_bye(db, six_players):
    """5 joueurs actifs (1 marqué inactif) → 2 paires + 1 bye, sans issue."""
    p1, p2, p3, p4, p5, p6 = six_players
    p6.is_active = False
    db.commit()

    r1 = make_round(db, 1)
    make_pairing(db, r1, 1, p1, p3)
    make_pairing(db, r1, 2, p2, p4)
    make_pairing(db, r1, 3, p5, None)  # bye

    result = validate_round(db, 1)
    assert result.valid is True
    assert result.stats.n_pairings == 2
    assert result.stats.n_byes == 1


# ── Détection des rematches ──────────────────────────────────────────────


def test_detect_rematch(db, four_players):
    """Alice vs Bob en R1, puis Alice vs Bob encore en R2 → erreur."""
    alice, bob, carol, dave = four_players

    r1 = make_round(db, 1, RoundStatus.DONE)
    make_pairing(db, r1, 1, alice, bob, PairingResult.WHITE_WINS)
    make_pairing(db, r1, 2, carol, dave, PairingResult.DRAW)

    r2 = make_round(db, 2)
    make_pairing(db, r2, 1, alice, bob)  # rematch !
    make_pairing(db, r2, 2, carol, dave)  # rematch aussi

    result = validate_round(db, 2)

    assert result.valid is False
    rematches = [i for i in result.errors if i.type == IssueType.REMATCH]
    assert len(rematches) == 2
    assert result.stats.n_rematches == 2


def test_detect_rematch_reverse_colors(db, four_players):
    """Le rematch doit être détecté quelles que soient les couleurs."""
    alice, bob, carol, dave = four_players

    r1 = make_round(db, 1, RoundStatus.DONE)
    make_pairing(db, r1, 1, alice, bob, PairingResult.WHITE_WINS)

    r2 = make_round(db, 2)
    # On inverse les couleurs : Bob blanc, Alice noir
    make_pairing(db, r2, 1, bob, alice)
    make_pairing(db, r2, 2, carol, dave)

    result = validate_round(db, 2)
    rematches = [i for i in result.errors if i.type == IssueType.REMATCH]
    assert len(rematches) == 1


def test_no_rematch_against_bye(db, four_players):
    """Un bye précédent ne doit PAS compter comme un 'match' à éviter."""
    alice, bob, carol, dave = four_players

    r1 = make_round(db, 1, RoundStatus.DONE)
    make_pairing(db, r1, 1, alice, bob, PairingResult.WHITE_WINS)
    make_pairing(db, r1, 2, carol, None)  # Carol a eu le bye

    r2 = make_round(db, 2)
    make_pairing(db, r2, 1, alice, carol)  # Première rencontre Alice-Carol
    make_pairing(db, r2, 2, bob, dave)

    result = validate_round(db, 2)
    rematches = [i for i in result.errors if i.type == IssueType.REMATCH]
    assert rematches == []


# ── Détection des byes dupliqués ─────────────────────────────────────────


def test_detect_duplicate_bye(db, six_players):
    """Un joueur ne doit pas recevoir deux byes."""
    p1, p2, p3, p4, p5, p6 = six_players
    p6.is_active = False
    db.commit()

    r1 = make_round(db, 1, RoundStatus.DONE)
    make_pairing(db, r1, 1, p1, p2, PairingResult.WHITE_WINS)
    make_pairing(db, r1, 2, p3, p4, PairingResult.DRAW)
    make_pairing(db, r1, 3, p5, None)  # bye à P5

    r2 = make_round(db, 2)
    make_pairing(db, r2, 1, p1, p3)
    make_pairing(db, r2, 2, p2, p4)
    make_pairing(db, r2, 3, p5, None)  # bye à P5 ENCORE — interdit

    result = validate_round(db, 2)
    assert result.valid is False
    dup = [i for i in result.errors if i.type == IssueType.DUPLICATE_BYE]
    assert len(dup) == 1
    assert p5.id in dup[0].player_ids


# ── Détection des streaks de couleurs ────────────────────────────────────


def test_detect_color_streak(db, four_players):
    """Trois Blancs d'affilée → warning."""
    alice, bob, carol, dave = four_players

    r1 = make_round(db, 1, RoundStatus.DONE)
    make_pairing(db, r1, 1, alice, bob, PairingResult.WHITE_WINS)  # alice=W
    make_pairing(db, r1, 2, carol, dave, PairingResult.DRAW)

    r2 = make_round(db, 2, RoundStatus.DONE)
    make_pairing(db, r2, 1, alice, carol, PairingResult.WHITE_WINS)  # alice=W
    make_pairing(db, r2, 2, bob, dave, PairingResult.DRAW)

    r3 = make_round(db, 3)
    make_pairing(db, r3, 1, alice, dave)  # alice=W → 3e fois consécutive
    make_pairing(db, r3, 2, bob, carol)

    result = validate_round(db, 3)

    # Pas une erreur, juste un warning
    assert result.valid is True
    streaks = [i for i in result.warnings if i.type == IssueType.COLOR_STREAK]
    assert len(streaks) >= 1
    assert any(alice.id in s.player_ids for s in streaks)
    assert result.stats.max_color_streak >= 3


def test_two_same_colors_ok(db, four_players):
    """Deux mêmes couleurs d'affilée est OK (limite à 2)."""
    alice, bob, carol, dave = four_players

    r1 = make_round(db, 1, RoundStatus.DONE)
    make_pairing(db, r1, 1, alice, bob, PairingResult.WHITE_WINS)
    make_pairing(db, r1, 2, carol, dave, PairingResult.DRAW)

    r2 = make_round(db, 2)
    make_pairing(db, r2, 1, alice, carol)  # alice = W deux fois → OK
    make_pairing(db, r2, 2, bob, dave)

    result = validate_round(db, 2)
    streaks = [i for i in result.warnings if i.type == IssueType.COLOR_STREAK]
    assert streaks == []
    assert result.stats.max_color_streak == 2


# ── Détection des joueurs manquants ou en double ────────────────────────


def test_detect_missing_player(db, four_players):
    """Si un joueur actif n'apparaît nulle part, erreur."""
    alice, bob, carol, dave = four_players

    r1 = make_round(db, 1)
    make_pairing(db, r1, 1, alice, bob)  # Carol et Dave absents !

    result = validate_round(db, 1)
    assert result.valid is False
    missing = [i for i in result.errors if i.type == IssueType.PLAYER_MISSING]
    assert len(missing) == 2
    missing_ids = {pid for issue in missing for pid in issue.player_ids}
    assert {carol.id, dave.id} == missing_ids


def test_detect_duplicated_player(db, four_players):
    """Si un joueur apparaît sur deux échiquiers, erreur."""
    alice, bob, carol, dave = four_players

    r1 = make_round(db, 1)
    make_pairing(db, r1, 1, alice, bob)
    make_pairing(db, r1, 2, alice, carol)  # Alice en double !

    result = validate_round(db, 1)
    assert result.valid is False
    dup = [i for i in result.errors if i.type == IssueType.PLAYER_DUPLICATED]
    assert len(dup) == 1
    assert alice.id in dup[0].player_ids


# ── Détection des joueurs inactifs inclus ───────────────────────────────


def test_detect_inactive_player_paired(db, four_players):
    """Un joueur marqué inactif ne doit pas être apparié."""
    alice, bob, carol, dave = four_players
    dave.is_active = False
    db.commit()

    r1 = make_round(db, 1)
    make_pairing(db, r1, 1, alice, bob)
    make_pairing(db, r1, 2, carol, dave)  # Dave inactif

    result = validate_round(db, 1)
    inactive = [i for i in result.errors if i.type == IssueType.INACTIVE_PLAYER]
    assert len(inactive) == 1
    assert dave.id in inactive[0].player_ids


# ── Cas combinés ─────────────────────────────────────────────────────────


def test_multiple_issues_reported_together(db, four_players):
    """Le validateur doit remonter tous les problèmes, pas s'arrêter au premier."""
    alice, bob, carol, dave = four_players

    r1 = make_round(db, 1, RoundStatus.DONE)
    make_pairing(db, r1, 1, alice, bob, PairingResult.WHITE_WINS)
    make_pairing(db, r1, 2, carol, dave, PairingResult.DRAW)

    r2 = make_round(db, 2)
    make_pairing(db, r2, 1, alice, bob)  # rematch
    make_pairing(db, r2, 2, carol, dave)  # rematch aussi

    result = validate_round(db, 2)
    assert result.valid is False
    assert result.stats.n_rematches == 2


def test_round_not_found(db):
    """Ronde inexistante → invalid + erreur."""
    result = validate_round(db, 99)
    assert result.valid is False
    assert len(result.errors) >= 1


# ── Test de non-régression : le bug réel de la ronde 5 ──────────────────


def test_regression_round5_real_bug(db):
    """
    Reproduit la situation du bug dimanche : un joueur de S1 doit être
    apparié, tous ses candidats S2 ont déjà été rencontrés, et l'algo
    naïf finit par réapparier deux joueurs qui s'étaient déjà affrontés.

    Le validateur DOIT le détecter.
    """
    # 4 joueurs minimum pour reproduire
    a = make_player(db, "Majdalani", 1500)
    b = make_player(db, "Guillon", 1500)
    c = make_player(db, "Tresson", 1500)
    d = make_player(db, "Tulet", 1500)

    # Ronde 1 : Majdalani vs Guillon
    r1 = make_round(db, 1, RoundStatus.DONE)
    make_pairing(db, r1, 1, a, b, PairingResult.WHITE_WINS)
    make_pairing(db, r1, 2, c, d, PairingResult.DRAW)

    # Rondes 2-4 fictives (juste pour atteindre R5)
    for n in (2, 3, 4):
        make_round(db, n, RoundStatus.DONE)

    # Ronde 5 : on reproduit le bug, Majdalani vs Guillon à nouveau
    r5 = make_round(db, 5)
    make_pairing(db, r5, 1, a, b)  # rematch !
    make_pairing(db, r5, 2, c, d)  # rematch aussi

    result = validate_round(db, 5)

    assert result.valid is False
    rematches = [i for i in result.errors if i.type == IssueType.REMATCH]
    assert len(rematches) == 2
    # Le détail doit contenir les vrais noms pour faciliter le diagnostic
    assert any("Majdalani" in i.detail for i in rematches)
