"""JSON Schema loading, validation, and export helpers."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import jsonschema
from pydantic import BaseModel

from contracts.models import AuditRecord, InvestigatorOutput, Scenario

CONTRACTS_DIR = Path(__file__).resolve().parent

EXPORTED_MODELS: dict[str, type[BaseModel]] = {
    "investigator_output.schema.json": InvestigatorOutput,
    "audit_record.schema.json": AuditRecord,
    "scenario.schema.json": Scenario,
}


def load_schema(filename: str) -> dict[str, Any]:
    """Load a JSON Schema file from the contracts directory."""
    path = CONTRACTS_DIR / filename
    return dict(json.loads(path.read_text(encoding="utf-8")))


def validate_json_schema(payload: dict[str, Any], schema_filename: str) -> None:
    """Validate a serialized dict against a JSON Schema in contracts/."""
    schema = load_schema(schema_filename)
    jsonschema.validate(instance=payload, schema=schema)


def export_missing_schemas(target_dir: Path = CONTRACTS_DIR) -> list[Path]:
    """Export JSON Schemas for models not already checked in as raw JSON Schema."""
    written: list[Path] = []
    for filename, model_cls in EXPORTED_MODELS.items():
        schema = model_cls.model_json_schema()
        schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
        out_path = target_dir / filename
        out_path.write_text(json.dumps(schema, indent=2) + "\n", encoding="utf-8")
        written.append(out_path)
    return written


if __name__ == "__main__":
    export_missing_schemas()
