"""Configuration, all from environment variables: no secrets or per-environment values in code."""
import os
from dataclasses import dataclass
from datetime import timedelta

REQUIRED = ("DATABASE_URL", "CLERK_ISSUER", "ALLOWED_ORIGINS")


@dataclass(frozen=True)
class Settings:
    database_url: str
    clerk_issuer: str  # the Clerk Frontend API URL, e.g. https://xxx.clerk.accounts.dev
    allowed_origins: tuple[str, ...]  # the frontend(s): CORS and the token's azp claim
    retention: timedelta = timedelta(hours=12)
    runs_per_user_per_day: int = 3
    runs_per_day: int = 30  # all users together: caps what you pay per day
    requests_per_minute: int = 120  # per user, any endpoint
    requests_per_minute_per_ip: int = 300  # signed in or not; people can share an address
    dev_mode: bool = False  # /docs, and tokens made by scripts.dev_token; never in production

    @classmethod
    def from_env(cls) -> "Settings":
        missing = [name for name in REQUIRED if not os.environ.get(name)]
        if missing:  # fail at startup, not on the first request
            raise RuntimeError(f"Missing environment variables: {', '.join(missing)} "
                               "(see .env.example)")
        env = os.environ
        return cls(
            database_url=env["DATABASE_URL"],
            clerk_issuer=env["CLERK_ISSUER"],
            allowed_origins=tuple(o.strip() for o in env["ALLOWED_ORIGINS"].split(",") if o.strip()),
            retention=timedelta(hours=float(env.get("RETENTION_HOURS", "12"))),
            runs_per_user_per_day=int(env.get("RUNS_PER_USER_PER_DAY", "3")),
            runs_per_day=int(env.get("RUNS_PER_DAY", "30")),
            requests_per_minute=int(env.get("REQUESTS_PER_MINUTE", "120")),
            requests_per_minute_per_ip=int(env.get("REQUESTS_PER_MINUTE_PER_IP", "300")),
            dev_mode=env.get("DEV_MODE", "").strip().lower() == "true",
        )
