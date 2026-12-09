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
# the service credential mechanism is still open in SH-03).
M3_KEYS = (
    "M3_OWNER_PASSWORD",
    "M3_APP_PASSWORD",
    "M1_OWNER_PASSWORD",
    "M1_APP_PASSWORD",
    "M2_M1_SERVICE_TOKEN",
    "M3_M1_SERVICE_TOKEN",
)

# EIE-48: M2's database roles, its conflict-token HMAC key, and the secret M3 sends to M2 in
# X-Service-Token. Kept separate from M3_KEYS so earlier files gain them without changes.
M2_KEYS = (
    "M2_OWNER_PASSWORD",
    "M2_APP_PASSWORD",
    "M2_COORDINATION_SECRET",
    "M3_M2_SERVICE_TOKEN",
)


def credentials(keys):
    return "".join(f"{key}={secrets.token_urlsafe(32)}\n" for key in keys)


def initialize(destination):
    try:
        with destination.open("x", encoding="utf-8", newline="\n") as file:
            file.write(credentials(D_KEYS + M3_KEYS + M2_KEYS))
        return "Created ignored Project/.env; keep its values private."
    except FileExistsError:
        with destination.open("r+", encoding="utf-8", newline="") as file:
            current = file.read()
            existing = set(re.findall(r"(?m)^[ \t]*(?:export[ \t]+)?(\w+)[ \t]*=", current))
            missing = [key for key in M3_KEYS + M2_KEYS if key not in existing]
            if missing:
                if current and not current.endswith(("\n", "\r")):
                    file.write("\n")
                file.write(credentials(missing))
                return "Added missing module keys to Project/.env; existing values preserved."
        return "Project/.env already has module credentials; left unchanged."


if __name__ == "__main__":
    destination = Path(__file__).resolve().parents[2] / ".env"
    print(initialize(destination))
