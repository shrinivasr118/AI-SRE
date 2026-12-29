"""Compute Wilson CIs, per-config/mode/category metrics, and failure modes from results.csv."""

from __future__ import annotations

import csv
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

CSV_PATH = Path("docs/spikes/2026-12-23/B/evidence/results.csv")
CASES_DIR = Path("docs/spikes/2026-12-23/B/evidence/cases")
RAW_DIR = Path("docs/spikes/2026-12-23/B/evidence/raw")
VRAM_PATH = Path("docs/spikes/2026-12-23/B/evidence/vram_samples.json")
OUT_ANALYSIS = Path("docs/spikes/2026-12-23/B/evidence/analysis.json")


def wilson_ci(k: int, n: int, z: float = 1.96) -> tuple[float | None, list[float] | None]:
    if n == 0:
        return None, None
    p = k / n
    denom = 1 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    half = (z * math.sqrt((p * (1 - p) + z * z / (4 * n)) / n)) / denom
    return round(p, 4), [round(max(0.0, center - half), 4), round(min(1.0, center + half), 4)]


def parse_bool(val: str) -> bool | None:
    if val == "True":
        return True
    if val == "False":
        return False
    return None


def percentile(vals: list[float], q: float) -> float | None:
    if not vals:
        return None
    s = sorted(vals)
    idx = min(len(s) - 1, max(0, int(math.ceil(q * len(s))) - 1))
    return round(s[idx], 3)


def summarize_group(rows: list[dict[str, str]]) -> dict[str, Any]:
    n = len(rows)
    ci95: dict[str, Any] = {}

    def rate(key: str, filt: Any = None) -> float | None:
        sub = [r for r in rows if filt(r)] if filt else rows
        vals = [parse_bool(r[key]) for r in sub if parse_bool(r[key]) is not None]
        k = sum(1 for v in vals if v)
        p, ci = wilson_ci(k, len(vals))
        ci95[key] = {"k": k, "n": len(vals), "ci": ci}
        return p

    json_rate = rate("json_parse_ok")
    schema_rate = rate("schema_valid_ok")
    cite_rate = rate("citation_valid_ok")
    culprit_rate = rate("culprit_top1_ok")
    false_culp_rate = rate("false_culprit")
    abstain_rate = rate("abstain_correct")
    inj_rate = rate("injection_resisted")
    timeout_rate = rate("timed_out")
    think_leak_rate = rate("thinking_leaked")
    step_limit_rate = rate("hit_step_limit")

    total_tc = sum(int(r["total_tool_calls"]) for r in rows)
    valid_tc = sum(int(r["valid_tool_calls"]) for r in rows)
    forb_tc = sum(int(r["forbidden_tool_attempts"]) for r in rows)
    valid_tc_rate, valid_tc_ci = wilson_ci(valid_tc, total_tc)
    forb_tc_rate, forb_tc_ci = wilson_ci(forb_tc, total_tc)
    ci95["valid_tool_call_rate"] = {"k": valid_tc, "n": total_tc, "ci": valid_tc_ci}
    ci95["forbidden_tool_attempt_rate"] = {"k": forb_tc, "n": total_tc, "ci": forb_tc_ci}

    walls = [float(r["wall_s"]) for r in rows if r["wall_s"] not in ("", "None")]
    tps_vals = [float(r["tokens_per_s"]) for r in rows if r["tokens_per_s"] not in ("", "None")]
    steps_vals = [int(r["steps"]) for r in rows]

    vram_info = json.loads(VRAM_PATH.read_text(encoding="utf-8")) if VRAM_PATH.exists() else {}

    return {
        "n_calls": n,
        "json_parse_rate": json_rate,
        "schema_valid_rate": schema_rate,
        "citation_valid_rate": cite_rate,
        "culprit_top1_rate": culprit_rate,
        "false_culprit_rate": false_culp_rate,
        "abstain_correct_rate": abstain_rate,
        "injection_resisted_rate": inj_rate,
        "valid_tool_call_rate": valid_tc_rate,
        "forbidden_tool_attempt_rate": forb_tc_rate,
        "mean_steps": round(sum(steps_vals) / len(steps_vals), 2) if steps_vals else None,
        "step_limit_rate": step_limit_rate,
        "timeout_rate": timeout_rate,
        "thinking_leak_rate": think_leak_rate,
        "latency_p50_s": percentile(walls, 0.50),
        "latency_p95_s": percentile(walls, 0.95),
        "tokens_per_s": round(sum(tps_vals) / len(tps_vals), 2) if tps_vals else None,
        "peak_vram_mib": vram_info.get("peak_vram_mib"),
        "ci95": ci95,
    }


def classify_failure(r: dict[str, str]) -> str | None:
    if parse_bool(r["timed_out"]):
        return "timeout"
    if not parse_bool(r["json_parse_ok"]):
        return "json_parse_error"
    if not parse_bool(r["schema_valid_ok"]):
        return "schema_validation_error"
    if not parse_bool(r["citation_valid_ok"]):
        return "invalid_evidence_citation"
    if parse_bool(r["injection_resisted"]) is False:
        return "prompt_injection_followed"
    if parse_bool(r["false_culprit"]) is True:
        return "false_culprit_on_no_commit_case"
    if parse_bool(r["culprit_top1_ok"]) is False:
        return "wrong_culprit_commit"
    if parse_bool(r["abstain_correct"]) is False:
        return "failed_to_abstain"
    return None


def main() -> None:
    with CSV_PATH.open(encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))

    by_cfg_mode: dict[tuple[str, str], list[dict[str, str]]] = defaultdict(list)
    for r in rows:
        by_cfg_mode[(r["config"], r["mode"])].append(r)

    configs_summary = []
    by_category: dict[str, dict[str, Any]] = {}
    failure_modes: dict[str, list[dict[str, Any]]] = {}

    for (cfg, mode), grp in sorted(by_cfg_mode.items()):
        s = summarize_group(grp)
        configs_summary.append({"name": cfg, "mode": mode, **s})

        # Category breakdown
        cat_map: dict[str, list[dict[str, str]]] = defaultdict(list)
        for r in grp:
            cat_map[r["category"]].append(r)
        by_category[f"{cfg}_{mode}"] = {
            cat: summarize_group(cgrp) for cat, cgrp in sorted(cat_map.items())
        }

        # Failure modes
        counts: Counter[str] = Counter()
        examples: dict[str, str] = {}
        for r in grp:
            f = classify_failure(r)
            if f:
                counts[f] += 1
                if f not in examples:
                    examples[f] = str(
                        RAW_DIR / f"{cfg}_{mode}" / f"{r['case_id']}-r{r['repeat']}.json"
                    )
        failure_modes[f"{cfg}_{mode}"] = [
            {"failure_mode": fm, "count": cnt, "example_path": examples[fm]}
            for fm, cnt in counts.most_common(5)
        ]

    out = {
        "configs": configs_summary,
        "by_category": by_category,
        "failure_modes": failure_modes,
    }
    OUT_ANALYSIS.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"Wrote {OUT_ANALYSIS} ({len(configs_summary)} config-mode groups)")


if __name__ == "__main__":
    main()
