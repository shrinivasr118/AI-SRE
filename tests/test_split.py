# tests/test_split.py
from pathlib import Path

from eval.split import assign, load_scenarios, split_scenarios_file

S = (
    {f"code-{i}": "code" for i in range(7)}
    | {f"decoy-{i}": "decoy" for i in range(4)}
    | {f"cfg-{i}": "config" for i in range(3)}
)


def test_deterministic() -> None:
    assert assign(S) == assign(S)


def test_every_category_in_both_splits() -> None:
    out = assign(S)
    for cat in ("code", "decoy", "config"):
        splits = {out[s] for s, c in S.items() if c == cat}
        assert splits == {"dev", "test"}


def test_seed_changes_assignment() -> None:
    assert assign(S, seed="a") != assign(S, seed="b")


def test_disjoint_and_covers_frozen_scenarios() -> None:
    scenarios = load_scenarios(Path("docs/scenarios.yaml"))
    split = split_scenarios_file(Path("docs/scenarios.yaml"))
    assert set(split.keys()) == set(scenarios.keys())
    assert len(split) == 24

    dev_ids = {sid for sid, label in split.items() if label == "dev"}
    test_ids = {sid for sid, label in split.items() if label == "test"}
    assert dev_ids.isdisjoint(test_ids)
    assert dev_ids | test_ids == set(scenarios.keys())
    assert 0.5 <= len(dev_ids) / len(split) <= 0.65


def test_adding_new_category_preserves_existing_assignments() -> None:
    baseline = assign(S)
    extended = assign(S | {"scale-01": "scale"})
    for sid, label in baseline.items():
        assert extended[sid] == label
