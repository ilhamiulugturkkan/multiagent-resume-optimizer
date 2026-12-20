"""Make a Clerk session token to call the API locally, before the frontend exists.

Development instances only: it creates a session for a user without them logging in, which
Clerk allows only with a development (sk_test_) secret key. The API itself never needs that key.

    python -m scripts.dev_token user_2abc...    # user id: Clerk dashboard > Users (sign in once first)

Then use it in /docs (Authorize button) or: curl -H "Authorization: Bearer <token>" ...
"""
import os
import sys
from pathlib import Path

import requests
from dotenv import load_dotenv

API = "https://api.clerk.com/v1"
LIFETIME_SECONDS = 600


def main() -> None:
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    key = os.environ.get("CLERK_SECRET_KEY", "")
    if not key.startswith("sk_test_"):  # never a production key: this skips the login
        sys.exit("Set CLERK_SECRET_KEY to a development key (sk_test_...) in .env")
    headers = {"Authorization": f"Bearer {key}"}

    session = requests.post(f"{API}/sessions", json={"user_id": sys.argv[1]},
                            headers=headers, timeout=10)
    session.raise_for_status()
    token = requests.post(f"{API}/sessions/{session.json()['id']}/tokens",
                          json={"expires_in_seconds": LIFETIME_SECONDS}, headers=headers, timeout=10)
    token.raise_for_status()
    print(token.json()["jwt"])


if __name__ == "__main__":
    main()
