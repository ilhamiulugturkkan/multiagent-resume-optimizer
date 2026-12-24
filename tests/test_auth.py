"""Clerk token checks, with an RSA key pair made for the tests in place of Clerk's."""
import base64
import hashlib
import hmac
import json
import time

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from backend.api.auth import AuthError, ClerkVerifier
from backend.api.limits import RateLimiter, StreamLimiter
from backend.api.settings import Settings

ISSUER = "https://test.clerk.accounts.dev"
ORIGIN = "https://app.example"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def claims(sub="user_alice", **changes) -> dict:
    now = int(time.time())
    body = {"sub": sub, "iss": ISSUER, "iat": now, "nbf": now, "exp": now + 3600,
            "azp": ORIGIN, "sid": "sess_1", "v": 2} | changes
    return {k: v for k, v in body.items() if v is not None}  # None: leave the claim out


def token(sub="user_alice", key=KEY, **changes) -> str:
    return jwt.encode(claims(sub, **changes), key, algorithm="RS256", headers={"kid": "test"})


def bearer(sub: str) -> dict:
    return {"Authorization": f"Bearer {token(sub)}"}


def verifier() -> ClerkVerifier:
    return ClerkVerifier(ISSUER, (ORIGIN,), key_for=lambda _: KEY.public_key())


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def hand_made(alg: str, secret: bytes | None) -> str:
    """Tokens no honest library would make: the classic forgery attempts."""
    head = _b64(json.dumps({"alg": alg, "typ": "JWT"}).encode())
    body = _b64(json.dumps(claims()).encode())
    sig = _b64(hmac.new(secret, f"{head}.{body}".encode(), hashlib.sha256).digest()) if secret else ""
    return f"{head}.{body}.{sig}"


PUBLIC_PEM = KEY.public_key().public_bytes(serialization.Encoding.PEM,
                                           serialization.PublicFormat.SubjectPublicKeyInfo)


def test_a_valid_token_gives_the_user_id():
    assert verifier().verify(token()) == "user_alice"


def test_small_clock_skew_is_tolerated():
    assert verifier().verify(token(exp=int(time.time()) - 2)) == "user_alice"


@pytest.mark.parametrize("bad", [
    pytest.param(token(key=OTHER_KEY), id="signed-by-someone-else"),
    pytest.param(token(exp=int(time.time()) - 60), id="expired"),
    pytest.param(token(nbf=int(time.time()) + 60), id="not-yet-valid"),
    pytest.param(token(iss="https://evil.clerk.accounts.dev"), id="other-issuer"),
    pytest.param(token(azp="https://evil.example"), id="issued-to-another-site"),
    pytest.param(token(sts="pending"), id="session-pending"),
    pytest.param(token(exp=None), id="no-expiry"),
    pytest.param(token(sub=None), id="no-user"),
    pytest.param(hand_made("none", None), id="alg-none-unsigned"),
    pytest.param(hand_made("HS256", PUBLIC_PEM), id="alg-confusion-public-key-as-hmac"),
    pytest.param("not-a-jwt", id="garbage"),
])
def test_bad_tokens_are_rejected(bad):
    with pytest.raises(AuthError):
        verifier().verify(bad)


def test_a_token_without_azp_is_accepted_only_in_dev_mode():
    # browser tokens always carry azp; the ones scripts.dev_token makes don't
    with pytest.raises(AuthError):
        verifier().verify(token(azp=None))
    dev = ClerkVerifier(ISSUER, (ORIGIN,), key_for=lambda _: KEY.public_key(), require_azp=False)
    assert dev.verify(token(azp=None)) == "user_alice"
    with pytest.raises(AuthError):  # a wrong origin is refused even there
        dev.verify(token(azp="https://evil.example"))


# ---- rate limit ----
def test_rate_limit_allows_up_to_the_limit_then_says_how_long_to_wait():
    now = [1000.0]
    limiter = RateLimiter(per_minute=2, clock=lambda: now[0])
    assert limiter.retry_after("alice") == 0 and limiter.retry_after("alice") == 0
    assert limiter.retry_after("alice") == 61  # the first hit leaves the window in 60s
    assert limiter.retry_after("bob") == 0  # per user
    now[0] += 60.5
    assert limiter.retry_after("alice") == 0


def test_rate_limit_forgets_idle_keys(monkeypatch):
    monkeypatch.setattr("backend.api.limits.MAX_KEYS", 3)
    now = [1000.0]
    limiter = RateLimiter(per_minute=1, clock=lambda: now[0])
    for key in ("a", "b"):
        limiter.retry_after(key)
    now[0] += 61
    limiter.retry_after("c")
    assert limiter.retry_after("d") == 0 and set(limiter._hits) == {"c", "d"}
    assert limiter.retry_after("c") > 0  # still counted


# ---- settings ----
def test_missing_settings_fail_at_startup(monkeypatch):
    for name in ("DATABASE_URL", "CLERK_ISSUER", "ALLOWED_ORIGINS"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DATABASE_URL", "postgresql://x")
    with pytest.raises(RuntimeError, match="CLERK_ISSUER, ALLOWED_ORIGINS"):
        Settings.from_env()


def test_settings_read_lists_and_numbers(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://x")
    monkeypatch.setenv("CLERK_ISSUER", ISSUER)
    monkeypatch.setenv("ALLOWED_ORIGINS", f"{ORIGIN}, http://localhost:5173")
    monkeypatch.setenv("RUNS_PER_USER_PER_DAY", "5")
    s = Settings.from_env()
    assert s.allowed_origins == (ORIGIN, "http://localhost:5173") and s.runs_per_user_per_day == 5


@pytest.mark.parametrize("value, on", [(None, False), ("", False), ("false", False), ("1", False), ("true", True)])
def test_dev_mode_is_off_unless_it_says_true(monkeypatch, value, on):
    for name, v in (("DATABASE_URL", "x"), ("CLERK_ISSUER", ISSUER), ("ALLOWED_ORIGINS", ORIGIN)):
        monkeypatch.setenv(name, v)
    monkeypatch.delenv("DEV_MODE", raising=False)
    if value is not None:
        monkeypatch.setenv("DEV_MODE", value)
    assert Settings.from_env().dev_mode is on


def test_stream_slots_are_counted_per_user_and_freed():
    s = StreamLimiter(per_user=2)
    assert s.acquire("alice") and s.acquire("alice") and not s.acquire("alice")
    assert s.acquire("bob")
    s.release("alice")
    assert s.acquire("alice")
