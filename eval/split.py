# eval/split.py
import hashlib
import math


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
    out = {}
    for ids in by_cat.values():
        ranked = sorted(ids, key=lambda s: _rank(seed, s))
        n_test = max(1, math.floor(len(ranked) * test_frac + 0.5)) if len(ranked) > 1 else 0
        for k, sid in enumerate(ranked):
            out[sid] = "test" if k < n_test else "dev"
    return out
