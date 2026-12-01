"""Operator commands, run on the server rather than through the web.

    python -m app.cli create-admin EMAIL "Full name"

The password is asked for without being shown. When input is piped, one line is read
instead, so it can be scripted without the password appearing in a command line.
"""

import argparse
import getpass
import sys

from pydantic import EmailStr, TypeAdapter, ValidationError

from app.core.database import get_session_factory
from app.core.errors import DomainError
from app.schemas.auth import RegisterRequest
from app.services import auth_service


def _ask_password() -> str:
    if not sys.stdin.isatty():
        return sys.stdin.readline().rstrip("\r\n")
    first = getpass.getpass("Password: ")
    if first != getpass.getpass("Repeat password: "):
        raise SystemExit("The passwords differ.")
    return first


def create_admin(email: str, full_name: str, password: str) -> str:
    try:
        # The same rules as registration, so an admin password is never weaker.
        checked = RegisterRequest(email=email, password=password, full_name=full_name)
        TypeAdapter(EmailStr).validate_python(email)
    except ValidationError as error:
        problems = "; ".join(
            f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in error.errors()
        )
        raise SystemExit(f"Not created: {problems}") from error
    with get_session_factory()() as db:
        try:
            auth_service.create_admin(db, checked.email, checked.password, checked.full_name)
        except DomainError as error:
            raise SystemExit(f"Not created: {error.message}") from error
    return f"Administrator {checked.email.lower()} created."


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    admin = commands.add_parser("create-admin", help="Create an administrator account")
    admin.add_argument("email")
    admin.add_argument("full_name")
    args = parser.parse_args(argv)
    print(create_admin(args.email, args.full_name, _ask_password()))


if __name__ == "__main__":
    main()
