# eval/split.py
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

import yaml


def _rank(seed: str, sid: str) -> str:
    return hashlib.sha256(f"{seed}:{sid}".encode()).hexdigest()


def assign(
    scenarios: dict[str, str],
    seed: str = "aisre-v1",
    test_frac: float = 0.4,
) -> dict[str, str]:
    """scenarios: {scenario_id: category} -> {scenario_id: 'dev'|'test'}"""
    by_cat: dict[str, list[str]] = {}
    for sid, cat in scenarios.items():
        by_cat.setdefault(cat, []).append(sid)
    out: dict[str, str] = {}
    for ids in by_cat.values():
        ranked = sorted(ids, key=lambda s: _rank(seed, s))
        n_test = max(1, math.floor(len(ranked) * test_frac + 0.5)) if len(ranked) > 1 else 0
        for k, sid in enumerate(ranked):
            out[sid] = "test" if k < n_test else "dev"
    return out


def load_scenarios(path: Path = Path("docs/scenarios.yaml")) -> dict[str, str]:
    """Load {scenario_id: category} mapping from docs/scenarios.yaml."""
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    return {str(item["id"]): str(item["category"]) for item in raw["scenarios"]}


def split_scenarios_file(
    path: Path = Path("docs/scenarios.yaml"),
    seed: str = "aisre-v1",
    test_frac: float = 0.4,
) -> dict[str, str]:
    """Compute the deterministic dev/test split from a scenarios YAML file."""
    return assign(load_scenarios(path), seed=seed, test_frac=test_frac)


if __name__ == "__main__":
    print(json.dumps(split_scenarios_file(), indent=2))
