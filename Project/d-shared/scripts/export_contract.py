"""Generate the public contract from the service; --check detects stale exports."""

import json
import sys
from pathlib import Path

from app.main import create_app
from app.settings import Settings

if __name__ == "__main__":
    app = create_app(Settings(csrf_secret="contract-export-only-not-a-runtime-secret"))
    destination = Path(__file__).resolve().parents[2] / "contracts" / "d-openapi.json"
    rendered = json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n"
    app.state.engine.dispose()
    if "--check" in sys.argv:
        if not destination.exists() or destination.read_text(encoding="utf-8") != rendered:
            raise SystemExit("Public contract is stale; run python -m scripts.export_contract")
        print("Public contract matches the service.")
    else:
        destination.write_text(rendered, encoding="utf-8", newline="\n")
        print("Updated Project/contracts/d-openapi.json")
