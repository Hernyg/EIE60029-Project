"""Export the current M3 OpenAPI without connecting to the database."""

import json
import sys
from pathlib import Path

from app.main import create_app


def render():
    app = create_app()
    schema = app.openapi()
    schema["components"]["securitySchemes"] = {
        "BearerSession": {"type": "http", "scheme": "bearer"}
    }
    for path, operations in schema["paths"].items():
        if path.startswith("/api/v1/"):
            for operation in operations.values():
                operation["security"] = [{"BearerSession": []}]
    app.state.repairs.engine.dispose()
    app.state.repairs.directory.http.close()
    return json.dumps(schema, indent=2, sort_keys=True) + "\n"


if __name__ == "__main__":
    destination = Path(__file__).resolve().parents[2] / "contracts" / "m3-openapi.json"
    rendered = render()
    if "--check" in sys.argv:
        if not destination.exists() or destination.read_text(encoding="utf-8") != rendered:
            raise SystemExit("M3 contract is stale; run python -m scripts.export_contract")
        print("M3 public contract matches the service.")
    else:
        destination.write_text(rendered, encoding="utf-8", newline="\n")
        print("Updated Project/contracts/m3-openapi.json")
