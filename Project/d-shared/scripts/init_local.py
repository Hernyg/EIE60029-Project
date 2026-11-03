"""Create development credentials once; never replace an existing environment file."""

import secrets
from pathlib import Path

if __name__ == "__main__":
    destination = Path(__file__).resolve().parents[2] / ".env"
    values = {
        key: secrets.token_urlsafe(32)
        for key in (
            "POSTGRES_PASSWORD",
            "D_OWNER_PASSWORD",
            "D_APP_PASSWORD",
            "D_CSRF_SECRET",
            "D_SEED_PASSWORD",
        )
    }
    try:
        with destination.open("x", encoding="utf-8", newline="\n") as file:
            file.write("".join(f"{key}={value}\n" for key, value in values.items()))
        print("Created ignored Project/.env; keep its values private.")
    except FileExistsError:
        print("Project/.env already exists; left unchanged.")
