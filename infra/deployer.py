"""Deploy one ShopLab service from a git commit via a temporary worktree."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import tempfile
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from contracts.models import DeployEvent

VALID_SERVICES = ("gateway", "orders", "inventory")
VALID_KINDS = ("code", "config", "flag", "rollback", "scale", "restart")
VALID_ACTORS = ("ci", "human", "agent", "scenario_injector")


def _default_runner(
    cmd: list[str],
    *,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603
        cmd,
        cwd=str(cwd) if cwd else None,
        env=env,
        check=True,
        text=True,
        capture_output=True,
    )


def _git_short_sha(
    repo_root: Path,
    ref: str,
    runner: Callable[..., subprocess.CompletedProcess[str]],
) -> str:
    res = runner(["git", "-C", str(repo_root), "rev-parse", "--short=12", ref])
    return res.stdout.strip()


def _last_sha_for_service(ledger_path: Path, service: str) -> str | None:
    if not ledger_path.exists():
        return None
    last_sha: str | None = None
    for line in ledger_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            data = json.loads(line)
        except json.JSONDecodeError:
            continue
        if data.get("service") == service and isinstance(data.get("commit_sha"), str):
            last_sha = data["commit_sha"]
    return last_sha


def deploy_service(
    service: str,
    commit: str = "HEAD",
    *,
    kind: str = "code",
    actor: str = "agent",
    previous_sha: str | None = None,
    repo_root: Path | None = None,
    compose_relpath: str = "shoplab/docker-compose.yml",
    ledger_path: Path | None = None,
    runner: Callable[..., subprocess.CompletedProcess[str]] = _default_runner,
) -> DeployEvent:
    """Build and start one service from `commit` in a temporary worktree and log DeployEvent."""
    if service not in VALID_SERVICES:
        raise ValueError(f"Unknown service {service!r}; expected one of {VALID_SERVICES}")
    if kind not in VALID_KINDS:
        raise ValueError(f"Unknown kind {kind!r}; expected one of {VALID_KINDS}")
    if actor not in VALID_ACTORS:
        raise ValueError(f"Unknown actor {actor!r}; expected one of {VALID_ACTORS}")

    project_root = Path(__file__).resolve().parent.parent
    if repo_root is None:
        shoplab_dir = project_root / "shoplab"
        if (shoplab_dir / ".git").exists():
            repo_root = shoplab_dir
        else:
            top = runner(["git", "rev-parse", "--show-toplevel"]).stdout.strip()
            repo_root = Path(top)
    if (
        compose_relpath == "shoplab/docker-compose.yml"
        and (repo_root / "docker-compose.yml").exists()
    ):
        compose_relpath = "docker-compose.yml"
    if ledger_path is None:
        ledger_path = project_root / "results" / "deploy_events.jsonl"

    short_sha = _git_short_sha(repo_root, commit, runner)
    if previous_sha is None:
        previous_sha = _last_sha_for_service(ledger_path, service)

    worktree_dir = Path(tempfile.mkdtemp(prefix=f"deployer-{service}-"))
    try:
        runner(
            [
                "git",
                "-C",
                str(repo_root),
                "worktree",
                "add",
                "--detach",
                str(worktree_dir),
                commit,
            ]
        )
        compose_file = worktree_dir / compose_relpath
        env = dict(os.environ)
        env["GIT_SHA"] = short_sha
        runner(
            [
                "docker",
                "compose",
                "-f",
                str(compose_file),
                "up",
                "-d",
                "--build",
                "--no-deps",
                service,
            ],
            cwd=compose_file.parent,
            env=env,
        )
    finally:
        try:
            runner(
                [
                    "git",
                    "-C",
                    str(repo_root),
                    "worktree",
                    "remove",
                    "--force",
                    str(worktree_dir),
                ]
            )
        except Exception:
            shutil.rmtree(worktree_dir, ignore_errors=True)

    event = DeployEvent(
        event_id=f"dep-{service}-{short_sha}-{uuid.uuid4().hex[:8]}",
        service=service,
        kind=kind,  # type: ignore[arg-type]
        commit_sha=short_sha,
        previous_sha=previous_sha,
        image=f"shoplab-{service}:{short_sha}",
        timestamp=datetime.now(UTC),
        actor=actor,  # type: ignore[arg-type]
    )

    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    with ledger_path.open("a", encoding="utf-8") as fh:
        fh.write(event.model_dump_json() + "\n")

    return event


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Deploy one ShopLab service from a git commit.")
    parser.add_argument("service", choices=VALID_SERVICES)
    parser.add_argument("--commit", default="HEAD")
    parser.add_argument("--kind", default="code", choices=VALID_KINDS)
    parser.add_argument("--actor", default="agent", choices=VALID_ACTORS)
    parser.add_argument("--previous-sha", default=None)
    parser.add_argument("--ledger", type=Path, default=None)
    args = parser.parse_args(argv)

    event = deploy_service(
        service=args.service,
        commit=args.commit,
        kind=args.kind,
        actor=args.actor,
        previous_sha=args.previous_sha,
        ledger_path=args.ledger,
    )
    print(event.model_dump_json())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
