"""Print an MCP token for one user (Day 17, task 4). It is valid for 8 hours.

    uv run python scripts/mcp_token.py you@example.com

Whoever holds the token can read that user's organisation's documents through the MCP server.
"""

import argparse
import asyncio

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from ai_service.core.config import get_settings
from ai_service.db.models import User
from ai_service.mcp_server.auth import create_mcp_token
from ai_service.services.auth_service import normalize_email


async def token_for(email: str) -> str:
    engine = create_async_engine(get_settings().DATABASE_URL, hide_parameters=True)
    try:
        async with async_sessionmaker(engine)() as session:
            user = await session.scalar(select(User).where(User.email == normalize_email(email)))
    finally:
        await engine.dispose()
    if user is None:
        raise SystemExit("No user with that email.")
    return create_mcp_token(user.id, user.tenant_id)


def main() -> None:
    parser = argparse.ArgumentParser(description="Print an MCP token for one user.")
    parser.add_argument("email")
    # only the token goes to stdout, so it can be put into a variable
    print(asyncio.run(token_for(parser.parse_args().email)))


if __name__ == "__main__":
    main()