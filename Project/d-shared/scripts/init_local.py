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


def initialize(destination):
    try:
        with destination.open("x", encoding="utf-8", newline="\n") as file:
            file.write(credentials(D_KEYS + MODULE_KEYS))
        return "Created ignored Project/.env; keep its values private."
    except FileExistsError:
        with destination.open("r+", encoding="utf-8", newline="") as file:
            current = file.read()
            existing = set(re.findall(r"(?m)^[ \t]*(?:export[ \t]+)?(\w+)[ \t]*=", current))
            missing = [key for key in MODULE_KEYS if key not in existing]
            if missing:
                if current and not current.endswith(("\n", "\r")):
                    file.write("\n")
                file.write(credentials(missing))
                return "Added missing module keys to Project/.env; existing values preserved."
        return "Project/.env already has module credentials; left unchanged."


if __name__ == "__main__":
    destination = Path(__file__).resolve().parents[2] / ".env"
    print(initialize(destination))
