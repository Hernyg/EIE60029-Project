"""Generate local credentials and add M3 keys to earlier environment files."""

import re
import secrets
from pathlib import Path

D_KEYS = (
    "POSTGRES_PASSWORD",
    "D_OWNER_PASSWORD",
    "D_APP_PASSWORD",
    "D_CSRF_SECRET",
    "D_SEED_PASSWORD",
)
M3_KEYS = ("M3_OWNER_PASSWORD", "M3_APP_PASSWORD")


def credentials(keys):
    return "".join(f"{key}={secrets.token_urlsafe(32)}\n" for key in keys)


def initialize(destination):
    try:
        with destination.open("x", encoding="utf-8", newline="\n") as file:
            file.write(credentials(D_KEYS + M3_KEYS))
        return "Created ignored Project/.env; keep its values private."
    except FileExistsError:
        with destination.open("r+", encoding="utf-8", newline="") as file:
            current = file.read()
            existing = set(re.findall(r"(?m)^[ \t]*(?:export[ \t]+)?(\w+)[ \t]*=", current))
            missing = [key for key in M3_KEYS if key not in existing]
            if missing:
                if current and not current.endswith(("\n", "\r")):
                    file.write("\n")
                file.write(credentials(missing))
                return "Added missing M3 credentials to Project/.env; existing values preserved."
        return "Project/.env already has M3 credentials; left unchanged."


if __name__ == "__main__":
    destination = Path(__file__).resolve().parents[2] / ".env"
    print(initialize(destination))
