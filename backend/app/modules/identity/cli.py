"""Identity command line. Admins are created only here, never over the web (D-021).

    make create-admin EMAIL=you@example.com
    uv run python -m app.modules.identity.cli create-admin --email you@example.com --name "Name"

An existing account is promoted to admin. For a new account the password is asked for
interactively (or read from the PRAVESH_ADMIN_PASSWORD environment variable, for scripts).
"""

import argparse
import asyncio
import getpass
import os
import sys

from email_validator import EmailNotValidError, validate_email

from app.core.db import SessionLocal, engine
from app.modules.identity import service
from app.modules.identity.schemas import PASSWORD_MAX, PASSWORD_MIN


def _ask_password() -> str:
    from_env = os.environ.get("PRAVESH_ADMIN_PASSWORD")
    if from_env:
        return from_env
    first = getpass.getpass("Password for the new admin: ")
    if getpass.getpass("Repeat the password: ") != first:
        sys.exit("The passwords don't match.")
    return first


async def _create_admin(email: str, name: str | None) -> None:
    try:
        email = validate_email(email, check_deliverability=False).normalized.lower()
    except EmailNotValidError as exc:
        sys.exit(f"That email isn't valid: {exc}")

    async with SessionLocal() as db:
        password = None
        if await service.get_user_by_email(db, email) is None:
            password = _ask_password()
            if not PASSWORD_MIN <= len(password) <= PASSWORD_MAX:
                sys.exit(f"The password must be {PASSWORD_MIN} to {PASSWORD_MAX} characters.")
        user, created = await service.create_or_promote_admin(
            db, email=email, name=name, password=password
        )
    await engine.dispose()
    action = "Created admin" if created else "Promoted to admin"
    print(f"{action}: {user.email}")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="identity")
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create-admin", help="Create an admin, or promote a user")
    create.add_argument("--email", required=True)
    create.add_argument("--name")
    args = parser.parse_args(argv)

    if args.command == "create-admin":
        if not args.email:
            sys.exit("Give an email: make create-admin EMAIL=you@example.com")
        asyncio.run(_create_admin(args.email, args.name))


if __name__ == "__main__":
    main()
