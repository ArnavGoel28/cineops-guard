"""Create an admin, or reset one who is locked out:  python -m api.create_admin you@example.com"""

import asyncio
import getpass
import sys

from dotenv import load_dotenv

load_dotenv()

from api.auth import save_admin  # noqa: E402
from mcp_server.database import init_db  # noqa: E402


async def main(email: str, password: str) -> None:
    await init_db()
    await save_admin(email, password)
    print(f"{email} can now sign in as an admin.")


if __name__ == "__main__":
    if len(sys.argv) != 2 or "@" not in sys.argv[1]:
        sys.exit("Usage: python -m api.create_admin you@example.com")
    first = getpass.getpass("Password (12 characters or more): ")
    if first != getpass.getpass("Repeat it: "):
        sys.exit("The passwords do not match.")
    try:
        asyncio.run(main(sys.argv[1].strip(), first))
    except ValueError as error:
        sys.exit(str(error))
