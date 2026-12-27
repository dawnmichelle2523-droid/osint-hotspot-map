#!/usr/bin/env python3
"""Create portal bootstrap accounts from environment variables.

Required for each account you want to seed:
  PORTAL_ADMIN_EMAIL + PORTAL_ADMIN_PASSWORD
  PORTAL_DEMO_EMAIL + PORTAL_DEMO_PASSWORD

Passwords are hashed before they are stored. Nothing is written if the
matching password variable is empty. An existing account keeps the password
already stored, including one chosen through the portal reset flow.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

os.environ.setdefault("DISABLE_BACKGROUND", "1")
os.environ.setdefault("DISABLE_HISTORICAL_SYNC", "1")

import portal_auth
import portal_store


def main() -> int:
    portal_store.init_db()
    created = portal_auth.seed_accounts()
    print(json.dumps({"ok": True, "admin": created.get("admin"), "demo": created.get("demo")}, indent=2))
    if not created.get("admin") and not created.get("demo"):
        print(
            "No accounts were written. Set PORTAL_ADMIN_EMAIL / PORTAL_ADMIN_PASSWORD "
            "and/or PORTAL_DEMO_EMAIL / PORTAL_DEMO_PASSWORD.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
