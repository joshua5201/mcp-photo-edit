"""Generate checked-in JSON Schemas for the public v1 contracts."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Final

from pydantic import BaseModel

from .models import (
    DocumentState,
    ErrorEnvelope,
    RenderCapabilities,
    RenderDiagnostics,
    RenderRequest,
    RenderResult,
    Revision,
    ServiceResponse,
)

SCHEMAS: Final[dict[str, type[BaseModel]]] = {
    "document-state": DocumentState,
    "revision": Revision,
    "diagnostics": RenderDiagnostics,
    "render-request": RenderRequest,
    "render-result": RenderResult,
    "error": ErrorEnvelope,
    "service-response": ServiceResponse,
    "capabilities": RenderCapabilities,
}


def schema_directory() -> Path:
    """Return the packaged schema directory."""

    return Path(__file__).resolve().parent / "schemas" / "v1"


def render_schema(model: type[BaseModel]) -> str:
    """Render one deterministic JSON Schema document."""

    return json.dumps(model.model_json_schema(), indent=2, sort_keys=True) + "\n"


def main() -> None:
    """Write every public schema to the repository."""

    target = schema_directory()
    target.mkdir(parents=True, exist_ok=True)
    for name, model in SCHEMAS.items():
        (target / f"{name}.schema.json").write_text(render_schema(model), encoding="utf-8")


if __name__ == "__main__":
    main()
