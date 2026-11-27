"""Ensure checked-in schemas stay synchronized with typed models."""

from __future__ import annotations

from mcp_photo_edit.core.schema import SCHEMAS, render_schema, schema_directory


def test_checked_in_schemas_match_models() -> None:
    target = schema_directory()

    for name, model in SCHEMAS.items():
        schema_path = target / f"{name}.schema.json"
        assert schema_path.read_text(encoding="utf-8") == render_schema(model)
