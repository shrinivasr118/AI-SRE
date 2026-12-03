# tests/test_split.py
from eval.split import assign

S = (
    {f"code-{i}": "code" for i in range(7)}
    | {f"decoy-{i}": "decoy" for i in range(4)}
    | {f"cfg-{i}": "config" for i in range(3)}
)


def test_deterministic():
    assert assign(S) == assign(S)


def test_every_category_in_both_splits():
    out = assign(S)
    for cat in ("code", "decoy", "config"):
        splits = {out[s] for s, c in S.items() if c == cat}
        assert splits == {"dev", "test"}


def test_seed_changes_assignment():
    assert assign(S, seed="a") != assign(S, seed="b")
