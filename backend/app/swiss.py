"""
Swiss pairing algorithm — version avec backtracking.

Améliorations par rapport à la version précédente :

1. **Backtracking dans chaque groupe de score** : au lieu de pairer en glouton
   et de relâcher la contrainte de rematch dès qu'on bute, on essaie toutes
   les combinaisons valides du groupe avant de relâcher quoi que ce soit.

2. **Float-down explicite** : si un groupe ne peut pas être apparié
   entièrement, on fait descendre un joueur au groupe suivant (typiquement
   le plus bas du groupe) et on réessaie.

3. **Hiérarchie des contraintes** (de la plus dure à la plus molle) :
     - Pas de rematch (quasi-absolu)
     - Pas de 3e couleur consécutive (règle FIDE)
     - Couleurs dues respectées (préférence forte)
     - Pairing top-half / bottom-half (préférence)

4. **Filet de sécurité** : `generate_pairings` retourne aussi un rapport
   listant les contraintes éventuellement relâchées. L'appelant peut décider
   de signaler à l'admin que l'appariement n'est pas idéal.

API publique :
    generate_pairings(db, round_number) -> list[dict]      # rétro-compatible
    generate_pairings_with_report(db, round_number) -> tuple[list[dict], dict]
"""

from dataclasses import dataclass, field
from typing import List, Optional, Set, Tuple

from sqlalchemy.orm import Session

from app.models import Pairing, PairingStatus, Player


# ── Constantes ────────────────────────────────────────────────────────────

MAX_COLOR_STREAK = 2  # 3 couleurs identiques d'affilée = violation


# ── Types internes ────────────────────────────────────────────────────────


@dataclass
class PairingReport:
    """Rapport de l'algo sur les choix faits."""
    n_float_downs: int = 0
    relaxed_color_constraints: int = 0
    forced_rematches: int = 0
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "n_float_downs": self.n_float_downs,
            "relaxed_color_constraints": self.relaxed_color_constraints,
            "forced_rematches": self.forced_rematches,
            "warnings": self.warnings,
        }


# ── Helpers couleurs (identiques à la version précédente) ────────────────


def _get_due_color(color_history: List[str]) -> str:
    """Renvoie 'w' ou 'b' — la couleur due au joueur selon son historique."""
    if not color_history:
        return "w"
    whites = color_history.count("w")
    blacks = color_history.count("b")
    if whites > blacks:
        return "b"
    if blacks > whites:
        return "w"
    return "b" if color_history[-1] == "w" else "w"


def _would_violate_color_rule(color_history: List[str], color: str) -> bool:
    """True si donner cette couleur ferait 3 fois la même d'affilée."""
    if len(color_history) < 2:
        return False
    return color_history[-1] == color and color_history[-2] == color


def _assign_colors(p1: Player, p2: Player) -> Tuple[Player, Player]:
    """Décide qui joue Blanc, qui joue Noir. Renvoie (blanc, noir)."""
    h1 = p1.get_color_history()
    h2 = p2.get_color_history()

    # Si donner une couleur à l'un crée un streak interdit, c'est l'autre qui la prend
    p1_can_w = not _would_violate_color_rule(h1, "w")
    p1_can_b = not _would_violate_color_rule(h1, "b")
    p2_can_w = not _would_violate_color_rule(h2, "w")
    p2_can_b = not _would_violate_color_rule(h2, "b")

    # Cas où une seule combinaison ne viole pas la règle dure
    if p1_can_w and p2_can_b and not (p1_can_b and p2_can_w):
        return p1, p2
    if p1_can_b and p2_can_w and not (p1_can_w and p2_can_b):
        return p2, p1

    # Sinon, on regarde les couleurs dues
    due1 = _get_due_color(h1)
    due2 = _get_due_color(h2)

    if due1 == "w" and due2 == "b":
        return p1, p2
    if due1 == "b" and due2 == "w":
        return p2, p1

    # Conflit : les deux veulent la même couleur. On départage avec
    # le ratio récent (3 dernières rondes).
    if due1 == "w":  # les deux veulent w
        blacks1 = h1[-3:].count("b") if h1 else 0
        blacks2 = h2[-3:].count("b") if h2 else 0
        return (p1, p2) if blacks1 >= blacks2 else (p2, p1)
    else:  # les deux veulent b
        whites1 = h1[-3:].count("w") if h1 else 0
        whites2 = h2[-3:].count("w") if h2 else 0
        return (p2, p1) if whites1 >= whites2 else (p1, p2)


def _pair_is_color_clean(p1: Player, p2: Player) -> bool:
    """True si on peut apparier p1 et p2 sans créer de streak interdit."""
    h1 = p1.get_color_history()
    h2 = p2.get_color_history()
    # Au moins une des deux attributions doit être propre
    opt_a = (not _would_violate_color_rule(h1, "w")
             and not _would_violate_color_rule(h2, "b"))
    opt_b = (not _would_violate_color_rule(h1, "b")
             and not _would_violate_color_rule(h2, "w"))
    return opt_a or opt_b


# ── Cœur : appariement d'un groupe avec backtracking ─────────────────────


def _pair_group_backtracking(
    group: List[Player],
    forbidden_pairs: Set[frozenset],
    allow_color_violation: bool = False,
) -> Optional[List[Tuple[Player, Player]]]:
    """
    Essaie de pairer entièrement un groupe sans rematch (et sans violation
    de couleur si possible). Retourne la liste de paires si succès,
    None si impossible.

    Stratégie : on fixe le premier joueur de la liste et on essaie
    successivement chaque partenaire compatible. Récursion sur le reste.
    """
    # Cas de base : groupe vide → succès
    if not group:
        return []
    # Taille impaire → impossible de tout pairer
    if len(group) % 2 == 1:
        return None

    first = group[0]
    rest = group[1:]

    for i, candidate in enumerate(rest):
        # Contrainte dure : pas de rematch
        key = frozenset((first.id, candidate.id))
        if key in forbidden_pairs:
            continue

        # Contrainte dure : pas de 3e couleur d'affilée
        if not allow_color_violation and not _pair_is_color_clean(first, candidate):
            continue

        # On essaie cette paire, on récurse sur le reste
        remaining = rest[:i] + rest[i + 1:]
        sub_result = _pair_group_backtracking(
            remaining, forbidden_pairs, allow_color_violation
        )
        if sub_result is not None:
            return [(first, candidate)] + sub_result

    return None


def _pair_group_strict(
    group: List[Player],
    forbidden_pairs: Set[frozenset],
    allow_color_violation: bool = False,
) -> Optional[List[Tuple[Player, Player]]]:
    """
    Apparie un groupe en respectant l'interdiction de rematch.
    Retourne None si impossible (l'appelant doit alors faire un float-down
    ou, en dernier recours, autoriser un rematch).
    """
    if not group:
        return []
    if len(group) % 2 == 1:
        return None
    return _pair_group_backtracking(group, forbidden_pairs, allow_color_violation)


def _pair_group_force_rematch(
    group: List[Player],
    report: PairingReport,
) -> List[Tuple[Player, Player]]:
    """
    Dernier recours absolu : on apparie en autorisant un rematch et toute
    violation de couleur. Garantit de retourner quelque chose, signale via
    le report.
    """
    result = _pair_group_backtracking(group, set(), allow_color_violation=True)
    if result is None:
        # Cas ultra-dégénéré : appariement séquentiel
        result = [(group[i], group[i + 1]) for i in range(0, len(group), 2)]
        report.warnings.append(
            f"Groupe de {len(group)} joueurs : appariement séquentiel de secours"
        )
    report.forced_rematches += 1
    report.warnings.append(
        f"Groupe de {len(group)} joueurs : RE-MATCH FORCÉ "
        f"(aucun float-down possible, à vérifier manuellement)"
    )
    return result


# ── Algorithme principal ─────────────────────────────────────────────────


def _build_forbidden_pairs(db: Session, players: List[Player]) -> Set[frozenset]:
    """
    Construit l'ensemble des paires interdites (rematches) via une query SQL.

    On évite volontairement `player.get_opponents()` qui passe par les
    relations SQLAlchemy en cache : si la session a déjà chargé un Player,
    ses collections white_pairings/black_pairings peuvent être obsolètes
    par rapport aux pairings créés ultérieurement dans la même session.
    """
    player_ids = {p.id for p in players}
    forbidden = set()

    # Query directe sur tous les Pairings impliquant nos joueurs
    rows = (
        db.query(Pairing.white_player_id, Pairing.black_player_id, Pairing.status)
        .filter(Pairing.white_player_id.in_(player_ids))
        .filter(Pairing.black_player_id.isnot(None))  # exclut les byes
        .all()
    )
    for wid, bid, status in rows:
        if status == PairingStatus.BYE.value:
            continue
        if wid in player_ids and bid in player_ids:
            forbidden.add(frozenset((wid, bid)))

    return forbidden


def _build_bye_history(db: Session, players: List[Player]) -> Set[int]:
    """Renvoie l'ensemble des ids de joueurs ayant déjà reçu un bye."""
    player_ids = {p.id for p in players}
    rows = (
        db.query(Pairing.white_player_id)
        .filter(Pairing.white_player_id.in_(player_ids))
        .filter(Pairing.status == PairingStatus.BYE.value)
        .all()
    )
    return {row[0] for row in rows}


def _select_bye_player(
    players: List[Player], bye_history: Set[int]
) -> Optional[Player]:
    """Sélectionne le joueur qui reçoit le bye : le plus bas n'en ayant pas eu."""
    for p in reversed(players):
        if p.id not in bye_history:
            return p
    # Tout le monde a déjà eu un bye → on prend le plus bas
    return players[-1] if players else None


def generate_pairings_with_report(
    db: Session, round_number: int
) -> Tuple[List[dict], PairingReport]:
    """
    Génère les appariements pour la ronde et retourne aussi un rapport.

    Returns:
        (pairings, report)
        - pairings: list[dict] avec white_player_id, black_player_id, board_number
        - report: PairingReport (n_float_downs, warnings, etc.)
    """
    report = PairingReport()

    # 1. Joueurs actifs triés par score puis rating
    active_players = db.query(Player).filter(Player.is_active == True).all()  # noqa: E712
    if len(active_players) < 2:
        raise ValueError("Not enough active players to generate pairings")

    players = sorted(active_players, key=lambda p: (-p.score, -p.lichess_rating))

    # 2. Bye si nombre impair
    bye_player = None
    bye_history = _build_bye_history(db, players)
    if len(players) % 2 == 1:
        bye_player = _select_bye_player(players, bye_history)
        if bye_player is not None:
            players.remove(bye_player)

    # 3. Construire les groupes de score (ordre décroissant)
    score_groups: dict = {}
    for p in players:
        score_groups.setdefault(p.score, []).append(p)

    sorted_scores = sorted(score_groups.keys(), reverse=True)

    # 4. Construire les paires interdites (via SQL direct, pas via les
    #    relations SQLAlchemy en cache)
    forbidden_pairs = _build_forbidden_pairs(db, players)

    # 4bis. Passe préliminaire : si le dernier groupe est inappariable
    # strictement (taille 2 avec un rematch obligatoire, ou plus
    # généralement aucune combinaison sans rematch), on fusionne avec
    # l'avant-dernier pour avoir plus de marge de manœuvre.
    # On itère du bas vers le haut tant que c'est nécessaire.
    while len(sorted_scores) >= 2:
        last_score = sorted_scores[-1]
        last_group = score_groups[last_score]

        # Le groupe est-il appariable sans rematch ?
        # On teste rapidement : si len < 2, problème de parité, on fusionne.
        if len(last_group) < 2:
            need_merge = True
        else:
            test = _pair_group_backtracking(
                last_group, forbidden_pairs, allow_color_violation=True
            )
            need_merge = (test is None)

        if not need_merge:
            break

        # Fusionner le dernier groupe avec l'avant-dernier
        prev_score = sorted_scores[-2]
        score_groups[prev_score].extend(last_group)
        report.warnings.append(
            f"Fusion préventive : groupe score {last_score} fusionné avec "
            f"score {prev_score} (dernier groupe inappariable)"
        )
        del score_groups[last_score]
        sorted_scores = sorted_scores[:-1]
        report.n_float_downs += len(last_group)

    # 5. Apparier groupe par groupe avec float-downs si nécessaire
    pairings_objs: List[Tuple[Player, Player]] = []
    floating_down: List[Player] = []

    for idx, score in enumerate(sorted_scores):
        group = floating_down + score_groups[score]
        floating_down = []
        is_last_group = (idx == len(sorted_scores) - 1)

        # Si groupe impair, on fait flotter le joueur le plus bas vers le suivant.
        if len(group) % 2 == 1:
            if not is_last_group:
                floater = group.pop()
                floating_down.append(floater)
                report.n_float_downs += 1
                report.warnings.append(
                    f"Float-down parité : {floater.name} descend du score {score}"
                )
            else:
                report.warnings.append(
                    f"Dernier groupe (score {score}) avec parité impaire"
                )

        if not group:
            continue

        # Tentative 1 : appariement strict (pas de rematch, pas de violation couleur)
        attempt = _pair_group_strict(group, forbidden_pairs,
                                     allow_color_violation=False)

        # Tentative 2 : on relâche les couleurs (toujours pas de rematch)
        if attempt is None:
            attempt = _pair_group_strict(group, forbidden_pairs,
                                         allow_color_violation=True)
            if attempt is not None:
                report.relaxed_color_constraints += 1
                report.warnings.append(
                    f"Groupe score {score} : contrainte couleur relâchée"
                )

        # Tentative 3 : float-down d'un ou plusieurs joueurs vers le groupe
        # suivant pour éviter le rematch forcé. On essaie en faisant flotter
        # le joueur le plus bas en premier (qui a le moins d'impact sur le
        # principe "score proche").
        if attempt is None and not is_last_group and len(group) >= 2:

            # Cas spécial : groupe de 2 inappariable → on fait flotter les
            # DEUX joueurs vers le groupe suivant. Pas de demi-groupe possible
            # à apparier, donc on déplace tout.
            if len(group) == 2:
                floating_down.extend(group)
                report.n_float_downs += 2
                names = ", ".join(p.name for p in group)
                report.warnings.append(
                    f"Float-down anti-rematch : groupe de 2 ({names}) "
                    f"descend entièrement du score {score}"
                )
                attempt = []  # rien à apparier dans ce groupe
            else:
                # Cas général : on essaie de faire flotter 1, 2, 3... joueurs
                # tout en gardant un sous-groupe pair appariable.
                for n_to_float in range(1, len(group)):
                    if (len(group) - n_to_float) % 2 != 0:
                        continue
                    if len(group) - n_to_float < 2:
                        break

                    candidate_group = group[:-n_to_float]
                    candidate_floats = group[-n_to_float:]

                    test_attempt = _pair_group_strict(
                        candidate_group, forbidden_pairs,
                        allow_color_violation=True,
                    )
                    if test_attempt is not None:
                        attempt = test_attempt
                        floating_down.extend(candidate_floats)
                        report.n_float_downs += n_to_float
                        names = ", ".join(f.name for f in candidate_floats)
                        report.warnings.append(
                            f"Float-down anti-rematch : {names} descend(ent) "
                            f"du score {score}"
                        )
                        break

        # Tentative 4 (dernier recours) : on accepte un rematch
        if attempt is None:
            attempt = _pair_group_force_rematch(group, report)

        pairings_objs.extend(attempt)

    # Si des joueurs ont "flotté" jusqu'à la fin sans être appariés
    if floating_down:
        report.warnings.append(
            f"{len(floating_down)} joueur(s) restant(s) après tous les groupes"
        )
        if len(floating_down) >= 2:
            attempt = _pair_group_strict(floating_down, forbidden_pairs,
                                         allow_color_violation=True)
            if attempt is None:
                attempt = _pair_group_force_rematch(floating_down, report)
            pairings_objs.extend(attempt)

    # 6. Décider des couleurs et construire le résultat
    result: List[dict] = []
    for p1, p2 in pairings_objs:
        white, black = _assign_colors(p1, p2)
        result.append({
            "white_player_id": white.id,
            "black_player_id": black.id,
        })

    # 7. Numéroter les échiquiers
    for i, pair in enumerate(result, 1):
        pair["board_number"] = i

    # 8. Ajouter le bye
    if bye_player:
        result.append({
            "white_player_id": bye_player.id,
            "black_player_id": None,
            "board_number": len(result) + 1,
        })

    return result, report


def generate_pairings(db: Session, round_number: int) -> List[dict]:
    """
    Génère les appariements pour la ronde.

    Wrapper rétro-compatible : conserve la même signature et le même retour
    que la version précédente. Pour obtenir aussi le rapport, utiliser
    `generate_pairings_with_report`.
    """
    pairings, _report = generate_pairings_with_report(db, round_number)
    return pairings
