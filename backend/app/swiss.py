"""
Swiss pairing algorithm — simplified Dutch FIDE system.

Rules:
1. Players with the same score are paired together (score groups)
2. No player faces the same opponent twice
3. Colors alternate as much as possible (max 2 same color in a row)
4. If odd number, the lowest-ranked player without a bye gets one

Within a score group, the top half plays the bottom half.
Color assignment tries to give the due color to both players.
"""

from typing import Optional
from sqlalchemy.orm import Session
from app.models import Player, Round, Pairing, PairingStatus, PairingResult, RoundStatus


def _get_due_color(color_history: list[str]) -> str:
    """
    Determine which color a player is 'due' based on history.
    Returns 'w' or 'b'.
    """
    if not color_history:
        return "w"

    # Count totals
    whites = color_history.count("w")
    blacks = color_history.count("b")

    # If played more of one color, due the other
    if whites > blacks:
        return "b"
    elif blacks > whites:
        return "w"

    # If equal, alternate from last
    return "b" if color_history[-1] == "w" else "w"


def _would_violate_color_rule(color_history: list[str], color: str) -> bool:
    """Check if assigning this color would give 3 in a row."""
    if len(color_history) < 2:
        return False
    return color_history[-1] == color and color_history[-2] == color


def _assign_colors(
    p1: Player, p2: Player
) -> tuple[Player, Player]:
    """
    Decide who plays white and who plays black.
    Returns (white_player, black_player).
    """
    h1 = p1.get_color_history()
    h2 = p2.get_color_history()
    due1 = _get_due_color(h1)
    due2 = _get_due_color(h2)

    # If one needs white and other needs black — perfect
    if due1 == "w" and due2 == "b":
        return p1, p2
    if due1 == "b" and due2 == "w":
        return p2, p1

    # Both want the same color — check who has stronger claim
    if due1 == "w" and due2 == "w":
        # Give white to whoever has played more blacks recently
        blacks1 = h1[-3:].count("b") if h1 else 0
        blacks2 = h2[-3:].count("b") if h2 else 0
        if blacks1 >= blacks2:
            return p1, p2
        return p2, p1

    # Both want black
    whites1 = h1[-3:].count("w") if h1 else 0
    whites2 = h2[-3:].count("w") if h2 else 0
    if whites1 >= whites2:
        return p2, p1
    return p1, p2


def generate_pairings(db: Session, round_number: int) -> list[dict]:
    """
    Generate Swiss pairings for the given round.
    Returns list of {white_player_id, black_player_id, board_number}.
    black_player_id is None for a bye.
    """
    # Get active players
    active_players = (
        db.query(Player)
        .filter(Player.is_active == True)
        .all()
    )

    if len(active_players) < 2:
        raise ValueError("Not enough active players to generate pairings")

    # Sort by score (desc), then by rating (desc) for tiebreaking
    players = sorted(active_players, key=lambda p: (-p.score, -p.lichess_rating))

    # Handle bye if odd number
    bye_player = None
    if len(players) % 2 == 1:
        # Find lowest-ranked player who hasn't had a bye
        for p in reversed(players):
            if not p.had_bye():
                bye_player = p
                break
        if bye_player is None:
            # Everyone has had a bye, give to lowest
            bye_player = players[-1]
        players.remove(bye_player)

    # Group by score
    score_groups: dict[float, list[Player]] = {}
    for p in players:
        score = p.score
        if score not in score_groups:
            score_groups[score] = []
        score_groups[score].append(p)

    # Generate pairings
    paired_ids: set[int] = set()
    pairings = []
    unpaired: list[Player] = []

    for score in sorted(score_groups.keys(), reverse=True):
        group = score_groups[score] + unpaired
        unpaired = []

        # Skip already paired
        group = [p for p in group if p.id not in paired_ids]

        if len(group) == 0:
            continue

        # Split into top half (S1) and bottom half (S2)
        mid = len(group) // 2
        s1 = group[:mid]
        s2 = group[mid:]

        # Try to pair S1[i] with S2[i]
        used_in_group: set[int] = set()
        for p1 in s1:
            opponents = p1.get_opponents()
            best_match = None
            for p2 in s2:
                if p2.id in used_in_group:
                    continue
                if p2.id in opponents:
                    continue  # already faced
                best_match = p2
                break

            if best_match is None:
                # Try anyone in s2 not yet used
                for p2 in s2:
                    if p2.id in used_in_group:
                        continue
                    best_match = p2
                    break

            if best_match:
                white, black = _assign_colors(p1, best_match)
                pairings.append({
                    "white_player_id": white.id,
                    "black_player_id": black.id,
                })
                used_in_group.add(best_match.id)
                paired_ids.add(p1.id)
                paired_ids.add(best_match.id)
            else:
                unpaired.append(p1)

        # Anyone in s2 not paired
        for p2 in s2:
            if p2.id not in paired_ids:
                unpaired.append(p2)

    # Handle remaining unpaired (float down)
    while len(unpaired) >= 2:
        p1 = unpaired.pop(0)
        matched = False
        for i, p2 in enumerate(unpaired):
            if p2.id not in p1.get_opponents():
                white, black = _assign_colors(p1, p2)
                pairings.append({
                    "white_player_id": white.id,
                    "black_player_id": black.id,
                })
                unpaired.pop(i)
                matched = True
                break
        if not matched and unpaired:
            # Force pair even if already faced (last resort)
            p2 = unpaired.pop(0)
            white, black = _assign_colors(p1, p2)
            pairings.append({
                "white_player_id": white.id,
                "black_player_id": black.id,
            })

    # If there's still one unpaired and no bye yet
    if unpaired and bye_player is None:
        bye_player = unpaired[0]
    elif unpaired and bye_player:
        # Force pair bye_player with the remaining one
        p2 = unpaired[0]
        white, black = _assign_colors(bye_player, p2)
        pairings.append({
            "white_player_id": white.id,
            "black_player_id": black.id,
        })
        bye_player = None

    # Add board numbers
    result = []
    for i, pair in enumerate(pairings, 1):
        pair["board_number"] = i
        result.append(pair)

    # Add bye
    if bye_player:
        result.append({
            "white_player_id": bye_player.id,
            "black_player_id": None,
            "board_number": len(result) + 1,
        })

    return result
