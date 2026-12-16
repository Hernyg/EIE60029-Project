"""Generate local credentials and add module keys to earlier environment files."""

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
# Module keys are appended to existing files, so earlier checkouts gain them on the next run.
# The *_M1_SERVICE_TOKEN values are shared secrets M2/M3 present to M1 (EIE-66 MVP stand-in;
# the service credential mechanism is still open in SH-03). M2_D_SERVICE_TOKEN is the secret M2
# sends to D in X-Service-Token for the EIE-69 approval routes.
MODULE_KEYS = (
    "M1_D_SERVICE_TOKEN",
    "M3_D_SERVICE_TOKEN",
    "M3_OWNER_PASSWORD",
    "M3_APP_PASSWORD",
    # Derives M1's daily room check-in codes (EIE-72).
    "M1_CHECK_IN_SECRET",
    "M1_OWNER_PASSWORD",
    "M1_APP_PASSWORD",
    "M2_M1_SERVICE_TOKEN",
    "M3_M1_SERVICE_TOKEN",
    "M2_D_SERVICE_TOKEN",
    "M2_OWNER_PASSWORD",
    "M2_APP_PASSWORD",
    "M2_M3_SERVICE_TOKEN",
    "M2_COORDINATION_SECRET",
)


def credentials(keys):
    return "".join(f"{key}={secrets.token_urlsafe(32)}\n" for key in keys)


# A known key with an empty value, e.g. a line copied from .env.example. Comments never match.
EMPTY = re.compile(
    r"(?m)^([ \t]*(?:export[ \t]+)?("
    + "|".join(D_KEYS + MODULE_KEYS)
    + r")[ \t]*=)[ \t]*(?=\r?\n|\r|\Z)"
)


def initialize(destination):
    try:
        with destination.open("x", encoding="utf-8", newline="\n") as file:
            file.write(credentials(D_KEYS + MODULE_KEYS))
        return "Created ignored Project/.env; keep its values private."
    except FileExistsError:
        with destination.open("r+", encoding="utf-8", newline="") as file:
            current = file.read()
            # Fill empty values in place, keeping each line's form and line ending.
            updated, filled = EMPTY.subn(
                lambda match: match.group(1) + secrets.token_urlsafe(32), current
            )
            existing = set(re.findall(r"(?m)^[ \t]*(?:export[ \t]+)?(\w+)[ \t]*=", updated))
            missing = [key for key in MODULE_KEYS if key not in existing]
            if missing:
                if updated and not updated.endswith(("\n", "\r")):
                    updated += "\n"
                updated += credentials(missing)
            if not filled and not missing:
                return "Project/.env already has module credentials; left unchanged."
            file.seek(0)
            file.write(updated)
            file.truncate()
        return "Filled empty or missing keys in Project/.env; existing values preserved."


if __name__ == "__main__":
    destination = Path(__file__).resolve().parents[2] / ".env"
    print(initialize(destination))
