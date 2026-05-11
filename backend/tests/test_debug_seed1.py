"""
Script de debug : reproduit le scénario qui échoue (seed=1) et affiche
tout ce qu'on a besoin de savoir pour comprendre les bugs jusqu'à R5.

À lancer comme un test pytest :
    pytest tests/test_debug_seed1.py -v -s
"""

import random
import pytest

from app.models import Pairing, PairingResult, PairingStatus, Player, RoundStatus
from app.swiss import (
    _build_forbidden_pairs,
    generate_pairings_with_report,
)

from tests.conftest import make_pairing, make_player, make_round
from tests.test_tournament_simulation import (
    _persist_round_pairings,
    _simulate_results,
)


def _print_round_diagnostics(db, round_num, before_pairing=True):
    """Affiche le classement et les paires interdites avant génération."""
    active = db.query(Player).filter(Player.is_active == True).all()
    sorted_players = sorted(active, key=lambda p: (-p.score, -p.lichess_rating))
    print(f"\nClassement avant R{round_num} :")
    for p in sorted_players:
        print(f"  {p.name:6s} : score={p.score:.1f}, "
              f"rating={p.lichess_rating}")

    forbidden = _build_forbidden_pairs(db, sorted_players)
    print(f"\nPaires interdites avant R{round_num} ({len(forbidden)}) :")
    by_id = {p.id: p for p in sorted_players}
    for pair in sorted(forbidden, key=lambda s: min(s)):
        ids = list(pair)
        n1, n2 = by_id[ids[0]].name, by_id[ids[1]].name
        print(f"  {n1} ↔ {n2}")
    return forbidden, by_id


def _print_pairings(db, pairings_data, forbidden, label):
    """Affiche les pairings + détecte les rematches."""
    print(f"\nPairings {label} générés :")
    rematches = []
    for pd in pairings_data:
        w = db.query(Player).get(pd["white_player_id"])
        b = (db.query(Player).get(pd["black_player_id"])
             if pd["black_player_id"] else None)
        flag = ""
        if b and frozenset((w.id, b.id)) in forbidden:
            flag = "  ⚠️ REMATCH !"
            rematches.append((w, b))
        print(f"  Éch{pd['board_number']:2d} : {w.name} (B) vs "
              f"{b.name if b else 'BYE'} (N){flag}")
    return rematches


def test_debug_seed1_full(db):
    """Joue 5 rondes avec seed=1 et affiche tout."""
    players = [
        make_player(db, f"P{i:02d}", 2000 - i * 50)
        for i in range(20)
    ]
    rng = random.Random(1)

    for round_num in range(1, 6):
        print("\n" + "=" * 70)
        print(f"RONDE {round_num}")
        print("=" * 70)

        rnd = make_round(db, round_num)
        db.expire_all()

        forbidden, _ = _print_round_diagnostics(db, round_num)

        pairings_data, report = generate_pairings_with_report(db, round_num)
        rematches = _print_pairings(db, pairings_data, forbidden,
                                    f"R{round_num}")
        print(f"\nReport R{round_num}: {report.to_dict()}")

        if rematches:
            print("\n" + "!" * 70)
            print(f"⚠️  REMATCHES À R{round_num} : {len(rematches)}")
            for w, b in rematches:
                print(f"  {w.name} (score {w.score}) vs "
                      f"{b.name} (score {b.score})")
            print("!" * 70)

        persisted = _persist_round_pairings(db, rnd, pairings_data)
        _simulate_results(db, persisted, rng)
        rnd.status = RoundStatus.DONE.value
        db.commit()

