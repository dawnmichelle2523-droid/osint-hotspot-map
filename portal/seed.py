"""Bootstrap portal admin and demo client accounts from the environment.

Passwords are never stored in the repository. Set PORTAL_ADMIN_EMAIL and
PORTAL_ADMIN_PASSWORD, and optionally PORTAL_DEMO_EMAIL and
PORTAL_DEMO_PASSWORD, then run:

    python -m portal.seed
"""

from __future__ import annotations

import argparse
import os
import sys

from portal import store


def seed_from_env() -> list[str]:
    created = []
    store.ensure_ready()
    admin_email = (os.environ.get("PORTAL_ADMIN_EMAIL") or "").strip()
    admin_password = os.environ.get("PORTAL_ADMIN_PASSWORD") or ""
    if admin_email and admin_password:
        store.upsert_user(
            email=admin_email,
            password=admin_password,
            role="admin",
            tenant="*",
            display_name=(os.environ.get("PORTAL_ADMIN_NAME") or "Dawn").strip() or "Dawn",
        )
        created.append(f"admin:{admin_email.lower()}")
    demo_email = (os.environ.get("PORTAL_DEMO_EMAIL") or "").strip()
    demo_password = os.environ.get("PORTAL_DEMO_PASSWORD") or ""
    if demo_email and demo_password:
        tenant = (os.environ.get("PORTAL_DEMO_TENANT") or "emerald").strip().lower() or "emerald"
        store.upsert_user(
            email=demo_email,
            password=demo_password,
            role="client",
            tenant=tenant,
            display_name=(os.environ.get("PORTAL_DEMO_NAME") or "Emerald client").strip(),
        )
        created.append(f"client:{demo_email.lower()}")
    return created


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Seed portal admin and demo client accounts from env vars.")
    parser.parse_args(argv)
    created = seed_from_env()
    if not created:
        print(
            "No accounts seeded. Set PORTAL_ADMIN_EMAIL and PORTAL_ADMIN_PASSWORD "
            "(and optionally PORTAL_DEMO_EMAIL / PORTAL_DEMO_PASSWORD).",
            file=sys.stderr,
        )
        return 1
    print("Seeded " + ", ".join(created))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
