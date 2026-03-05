import httpx
from typing import Optional
from app.config import settings

LICHESS_BASE = "https://lichess.org"


async def exchange_code_for_token(code: str) -> Optional[str]:
    """Exchange OAuth2 authorization code for access token."""
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            f"{LICHESS_BASE}/api/token",
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": settings.lichess_redirect_uri,
                "client_id": settings.lichess_client_id,
                "client_secret": settings.lichess_client_secret,
            },
        )
        if resp.status_code == 200:
            return resp.json().get("access_token")
    return None


async def get_lichess_profile(access_token: str) -> Optional[dict]:
    """Fetch the authenticated user's Lichess profile."""
    async with httpx.AsyncClient() as client:
        resp = await client.get(
            f"{LICHESS_BASE}/api/account",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        if resp.status_code == 200:
            return resp.json()
    return None


async def get_lichess_user(username: str) -> Optional[dict]:
    """Fetch a public Lichess user profile (no auth needed)."""
    async with httpx.AsyncClient() as client:
        resp = await client.get(f"{LICHESS_BASE}/api/user/{username}")
        if resp.status_code == 200:
            return resp.json()
    return None


def extract_rating(profile: dict, perf: str = "rapid") -> int:
    """Extract a rating from Lichess profile. Defaults to rapid."""
    perfs = profile.get("perfs", {})
    for key in [perf, "classical", "rapid", "blitz", "bullet"]:
        if key in perfs and "rating" in perfs[key]:
            return perfs[key]["rating"]
    return 1500


async def get_games_between(
    user1: str, user2: str, since_timestamp: Optional[int] = None
) -> list[dict]:
    """
    Fetch recent games between two Lichess users.
    Returns a list of game dicts.
    Uses Lichess API: GET /api/games/user/{username}?vs={opponent}
    """
    params = {
        "vs": user2,
        "max": 5,
        "rated": "false",  # tournament games may be unrated
        "pgnInJson": "true",
    }
    if since_timestamp:
        params["since"] = since_timestamp

    headers = {"Accept": "application/x-ndjson"}
    games = []

    async with httpx.AsyncClient() as client:
        resp = await client.get(
            f"{LICHESS_BASE}/api/games/user/{user1}",
            params=params,
            headers=headers,
            timeout=10.0,
        )
        if resp.status_code == 200:
            for line in resp.text.strip().split("\n"):
                if line.strip():
                    import json
                    try:
                        games.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue
    return games


def determine_result_from_game(game: dict, white_lichess: str) -> Optional[str]:
    """
    Determine the result string from a Lichess game object.
    Returns '1-0', '0-1', '½-½', or None if undetermined.
    """
    winner = game.get("winner")
    players = game.get("players", {})

    # Find out who played white in this Lichess game
    game_white = players.get("white", {}).get("user", {}).get("id", "").lower()

    if winner is None:
        return "½-½"
    elif winner == "white":
        if game_white == white_lichess.lower():
            return "1-0"
        else:
            return "0-1"
    elif winner == "black":
        if game_white == white_lichess.lower():
            return "0-1"
        else:
            return "1-0"
    return None
