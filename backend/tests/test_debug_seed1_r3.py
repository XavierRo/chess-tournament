"""
Script de debug : reproduit le scénario qui échoue (seed=1, R3) et affiche
tout ce qu'on a besoin de savoir pour comprendre le bug.

À lancer comme un test pytest : place-le dans backend/tests/ et lance-le
avec :
    pytest tests/test_debug_seed1.py -v -s
Le -s est important : il désactive la capture de stdout pour voir les prints.
"""

import random
import pytest

from app.models import Pairing, PairingResult, PairingStatus, Player
from app.swiss import (
    _build_forbidden_pairs,
    _pair_group_backtracking,
    generate_pairings_with_report,
)
from app.pairing_validator import validate_round

from tests.conftest import make_pairing, make_player, make_round
from tests.test_tournament_simulation import (
    _persist_round_pairings,
    _simulate_results,
)
from app.models import RoundStatus


def test_debug_seed1_round3(db):
    """Reproduit pas-à-pas le scénario qui foire et affiche les détails."""
    # Recrée les 20 joueurs exactement comme la fixture
    players = [
        make_player(db, f"P{i:02d}", 2000 - i * 50)
        for i in range(20)
    ]

    rng = random.Random(1)  # MÊME SEED qu'en R1

    # ─── Ronde 1 ────────────────────────────────────────────
    print("\n" + "=" * 70)
    print("RONDE 1")
    print("=" * 70)
    rnd1 = make_round(db, 1)
    db.expire_all()
    pairings_data, report1 = generate_pairings_with_report(db, 1)
    print("Pairings générés :")
    for pd in pairings_data:
        w = db.query(Player).get(pd["white_player_id"])
        b = (db.query(Player).get(pd["black_player_id"])
             if pd["black_player_id"] else None)
        print(f"  Éch{pd['board_number']:2d} : {w.name} (B) vs "
              f"{b.name if b else 'BYE'} (N)")
    print(f"Report R1: {report1.to_dict()}")
    persisted1 = _persist_round_pairings(db, rnd1, pairings_data)
    _simulate_results(db, persisted1, rng)
    rnd1.status = RoundStatus.DONE.value
    db.commit()

    # ─── Ronde 2 ────────────────────────────────────────────
    print("\n" + "=" * 70)
    print("RONDE 2")
    print("=" * 70)
    rnd2 = make_round(db, 2)
    db.expire_all()

    # Avant génération : on inspecte ce que l'algo va voir
    active = db.query(Player).filter(Player.is_active == True).all()
    sorted_players = sorted(active, key=lambda p: (-p.score, -p.lichess_rating))
    print(f"\nClassement avant R2 :")
    for p in sorted_players:
        print(f"  {p.name:6s} : score={p.score:.1f}, rating={p.lichess_rating}")

    forbidden_before_r2 = _build_forbidden_pairs(db, sorted_players)
    print(f"\nPaires interdites avant R2 ({len(forbidden_before_r2)}) :")
    by_id = {p.id: p for p in sorted_players}
    for pair in sorted(forbidden_before_r2, key=lambda s: min(s)):
        ids = list(pair)
        n1, n2 = by_id[ids[0]].name, by_id[ids[1]].name
        print(f"  {n1} ↔ {n2}")

    pairings_data, report2 = generate_pairings_with_report(db, 2)
    print(f"\nPairings R2 générés :")
    for pd in pairings_data:
        w = db.query(Player).get(pd["white_player_id"])
        b = (db.query(Player).get(pd["black_player_id"])
             if pd["black_player_id"] else None)
        is_rematch = ""
        if b and frozenset((w.id, b.id)) in forbidden_before_r2:
            is_rematch = "  ⚠️ REMATCH !"
        print(f"  Éch{pd['board_number']:2d} : {w.name} (B) vs "
              f"{b.name if b else 'BYE'} (N){is_rematch}")
    print(f"Report R2: {report2.to_dict()}")
    persisted2 = _persist_round_pairings(db, rnd2, pairings_data)
    _simulate_results(db, persisted2, rng)
    rnd2.status = RoundStatus.DONE.value
    db.commit()

    # ─── Ronde 3 (la fautive) ───────────────────────────────
    print("\n" + "=" * 70)
    print("RONDE 3 (ronde du bug)")
    print("=" * 70)
    rnd3 = make_round(db, 3)
    db.expire_all()

    active = db.query(Player).filter(Player.is_active == True).all()
    sorted_players = sorted(active, key=lambda p: (-p.score, -p.lichess_rating))
    print(f"\nClassement avant R3 :")
    for p in sorted_players:
        print(f"  {p.name:6s} : score={p.score:.1f}, rating={p.lichess_rating}")

    forbidden_before_r3 = _build_forbidden_pairs(db, sorted_players)
    print(f"\nPaires interdites avant R3 ({len(forbidden_before_r3)}) :")
    by_id = {p.id: p for p in sorted_players}
    for pair in sorted(forbidden_before_r3, key=lambda s: min(s)):
        ids = list(pair)
        n1, n2 = by_id[ids[0]].name, by_id[ids[1]].name
        print(f"  {n1} ↔ {n2}")

    pairings_data, report3 = generate_pairings_with_report(db, 3)
    print(f"\nPairings R3 générés :")
    rematches = []
    for pd in pairings_data:
        w = db.query(Player).get(pd["white_player_id"])
        b = (db.query(Player).get(pd["black_player_id"])
             if pd["black_player_id"] else None)
        is_rematch = ""
        if b and frozenset((w.id, b.id)) in forbidden_before_r3:
            is_rematch = "  ⚠️ REMATCH !"
            rematches.append((w, b))
        print(f"  Éch{pd['board_number']:2d} : {w.name} (B) vs "
             f"{b.name if b else 'BYE'} (N){is_rematch}")
    print(f"Report R3: {report3.to_dict()}")

    if rematches:
        print("\n" + "!" * 70)
        print(f"REMATCHES DÉTECTÉS : {len(rematches)}")
        for w, b in rematches:
            print(f"  {w.name} vs {b.name}")

            # Pour chacun, on examine son groupe de score
            score_w = w.score
            same_score = [p for p in sorted_players if p.score == score_w]
            print(f"\n  Groupe de score {score_w} ({len(same_score)} joueurs):")
            for p in same_score:
                forbidden_for_p = [
                    by_id[list(pair - {p.id})[0]].name
                    for pair in forbidden_before_r3
                    if p.id in pair
                ]
                in_group_forbidden = [
                    n for n in forbidden_for_p
                    if any(q.name == n for q in same_score)
                ]
                print(f"    {p.name} : déjà joué dans le groupe contre "
                      f"{in_group_forbidden or 'personne'}")
        print("!" * 70)
