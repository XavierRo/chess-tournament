import hashlib
import base64
import secrets
import json
import httpx
from typing import Optional
from app.config import settings

LICHESS_BASE = "https://lichess.org"

# ── PKCE helpers ──

# In-memory store for code_verifier keyed by state
# In production with multiple replicas, use Redis or similar
_pkce_store: dict[str, str] = {}


def generate_pkce() -> tuple[str, str, str]:
    """
    Generate PKCE code_verifier, code_challenge, and state.
    Returns (code_verifier, code_challenge, state).
    """
    code_verifier = secrets.token_urlsafe(64)  # 43-128 chars
    digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
    code_challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    state = secrets.token_urlsafe(32)
    return code_verifier, code_challenge, state


def store_pkce(state: str, code_verifier: str):
    """Store the code_verifier for later retrieval during token exchange."""
    _pkce_store[state] = code_verifier


def retrieve_pkce(state: str) -> Optional[str]:
    """Retrieve and consume the code_verifier for a given state."""
    return _pkce_store.pop(state, None)


# ── OAuth2 + PKCE ──

def build_auth_url() -> tuple[str, str]:
    """
    Build the Lichess OAuth2 authorization URL with PKCE.
    Returns (authorization_url, state).
    """
    code_verifier, code_challenge, state = generate_pkce()
    store_pkce(state, code_verifier)

    url = (
        f"{LICHESS_BASE}/oauth"
        f"?response_type=code"
        f"&client_id={settings.lichess_client_id}"
        f"&redirect_uri={settings.lichess_redirect_uri}"
        f"&code_challenge_method=S256"
        f"&code_challenge={code_challenge}"
        f"&state={state}"
        f"&scope=email:read"
    )
    return url, state


async def exchange_code_for_token(code: str, state: str) -> Optional[str]:
    """
    Exchange OAuth2 authorization code for access token using PKCE.
    No client_secret — Lichess uses PKCE instead.
    """
    code_verifier = retrieve_pkce(state)
    if not code_verifier:
        return None

    async with httpx.AsyncClient() as client:
        resp = await client.post(
            f"{LICHESS_BASE}/api/token",
            data={
                "grant_type": "authorization_code",
                "code": code,
                "code_verifier": code_verifier,
                "redirect_uri": settings.lichess_redirect_uri,
                "client_id": settings.lichess_client_id,
            },
        )
        if resp.status_code == 200:
            return resp.json().get("access_token")
    return None


# ── Lichess API ──

async def get_lichess_profile(access_token: str) -> Optional[dict]:
    """Fetch the authenticated user's Lichess profile via GET /api/account."""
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


async def check_team_membership(username: str, team_id: str) -> bool:
    """
    Check if a user is a member of a Lichess team.
    Uses GET /api/team/{teamId}/users and streams through members
    looking for the username (case-insensitive).
    """
    import logging
    logger = logging.getLogger("lichess")

    if not team_id:
        logger.info("No team_id configured, granting access")
        return True

    logger.info(f"Checking membership of '{username}' in team '{team_id}'")
    headers = {"Accept": "application/x-ndjson"}
    member_count = 0
    try:
        async with httpx.AsyncClient() as client:
            async with client.stream(
                "GET",
                f"{LICHESS_BASE}/api/team/{team_id}/users",
                headers=headers,
                timeout=30.0,
            ) as resp:
                logger.info(f"Lichess team API response: {resp.status_code}")
                if resp.status_code != 200:
                    logger.warning(f"Team API returned {resp.status_code}, granting access")
                    return True  # Fail open if team not found
                async for line in resp.aiter_lines():
                    if not line.strip():
                        continue
                    try:
                        user = json.loads(line)
                        member_count += 1
                        user_id = user.get("id", "").lower()
                        user_name = user.get("username", "").lower()
                        if user_name == username.lower() or user_id == username.lower():
                            logger.info(f"Found '{username}' in team (checked {member_count} members)")
                            return True
                    except json.JSONDecodeError:
                        continue
    except Exception as e:
        logger.warning(f"Team check failed with exception: {e}, granting access")
        return True
    logger.info(f"'{username}' NOT found in team '{team_id}' (checked {member_count} members)")
    return False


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
    Uses Lichess API: GET /api/games/user/{username}?vs={opponent}
    """
    params = {
        "vs": user2,
        "max": 5,
        "rated": "false",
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
    game_white = players.get("white", {}).get("user", {}).get("id", "").lower()

    if winner is None:
        return "½-½"
    elif winner == "white":
        return "1-0" if game_white == white_lichess.lower() else "0-1"
    elif winner == "black":
        return "0-1" if game_white == white_lichess.lower() else "1-0"
    return None
