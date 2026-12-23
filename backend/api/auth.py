"""Clerk session tokens: signed JWTs, verified here with Clerk's public keys.

No passwords or OAuth here: Clerk handles the GitHub/Google login. The browser sends the
short-lived session token as `Authorization: Bearer <jwt>`; we check that Clerk signed it,
that it's current, and that it was issued to our frontend. Then `sub` is the user id.
"""
import logging
from collections.abc import Callable

import jwt

logger = logging.getLogger(__name__)

LEEWAY_SECONDS = 5  # clock skew between Clerk and us


class AuthError(Exception):
    """The token is missing, forged, expired or not for us. The reason is logged, not returned."""


class ClerkVerifier:
    def __init__(self, issuer: str, authorized_parties: tuple[str, ...],
                 key_for: Callable[[str], object] | None = None, require_azp: bool = True):
        self.issuer = issuer.rstrip("/")
        self.authorized_parties = set(authorized_parties)
        self.require_azp = require_azp
        if key_for is None:  # Clerk's public keys, fetched once and cached; tests pass their own
            jwks = jwt.PyJWKClient(f"{self.issuer}/.well-known/jwks.json", cache_keys=True,
                                   lifespan=3600, timeout=5)
            key_for = lambda token: jwks.get_signing_key_from_jwt(token).key  # noqa: E731
        self._key_for = key_for

    def verify(self, token: str) -> str:
        """Return the user id, or raise AuthError."""
        try:
            claims = jwt.decode(
                token, self._key_for(token),
                algorithms=["RS256"],  # fixed: never trust the token's own "alg" header
                issuer=self.issuer, leeway=LEEWAY_SECONDS,
                options={"require": ["exp", "nbf", "iat", "iss", "sub"]})
        except jwt.PyJWTError as e:
            logger.info("rejected token: %s", e)
            raise AuthError from e
        # azp: the origin the token was issued to. Stops a token from another site being reused.
        # Browser tokens always have it; ones from scripts.dev_token don't (DEV_MODE accepts them).
        azp = claims.get("azp")
        if (azp is not None or self.require_azp) and azp not in self.authorized_parties:
            logger.info("rejected token: azp %r", azp)
            raise AuthError
        if claims.get("sts") == "pending":  # signed in but the session isn't finished
            raise AuthError
        return claims["sub"]
