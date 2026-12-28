import json
import subprocess
from pathlib import Path

import jsonschema

from infra.deployer import deploy_service

SCHEMA_PATH = Path(__file__).resolve().parent.parent / "contracts" / "deploy_events.schema.json"


def test_deployer_writes_valid_ledger_line(tmp_path: Path) -> None:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    ledger = tmp_path / "deploy_events.jsonl"
    calls: list[tuple[list[str], str | None]] = []

    def fake_runner(
        cmd: list[str],
        *,
        cwd: Path | None = None,
        env: dict[str, str] | None = None,
    ) -> subprocess.CompletedProcess[str]:
        calls.append((cmd, env.get("GIT_SHA") if env else None))
        stdout = "abc1234def56\n" if "rev-parse" in cmd else ""
        return subprocess.CompletedProcess(cmd, 0, stdout=stdout, stderr="")

    ev1 = deploy_service(
        "orders",
        commit="HEAD",
        kind="code",
        actor="agent",
        repo_root=tmp_path,
        ledger_path=ledger,
        runner=fake_runner,
    )
    ev2 = deploy_service(
        "orders",
        commit="HEAD~1",
        kind="rollback",
        actor="agent",
        repo_root=tmp_path,
        ledger_path=ledger,
        runner=fake_runner,
    )

    lines = ledger.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 2
    for line in lines:
        obj = json.loads(line)
        jsonschema.validate(instance=obj, schema=schema)

    assert ev1.previous_sha is None
    assert ev2.previous_sha == ev1.commit_sha

    compose_calls = [c for c in calls if "compose" in c[0]]
    assert len(compose_calls) == 2
    assert compose_calls[0][1] == "abc1234def56"
    assert "--no-deps" in compose_calls[0][0]
    assert "orders" in compose_calls[0][0]
