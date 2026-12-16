"""PC-G4 registered-run safeguards, checked without any key (a temporary git repository
stands in for the frozen checkout; nothing here generates an evaluation well)."""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import subprocess
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("pc_g4_run", ROOT / "scripts/phasec/pc_g4_run.py")
assert _spec is not None
assert _spec.loader is not None
run = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(run)


def _git(repo: Path, *a: str) -> str:
    env = dict(
        os.environ,
        GIT_AUTHOR_NAME="t",
        GIT_AUTHOR_EMAIL="t@example.invalid",
        GIT_COMMITTER_NAME="t",
        GIT_COMMITTER_EMAIL="t@example.invalid",
    )
    return subprocess.run(
        ["git", *a], cwd=repo, check=True, capture_output=True, text=True, env=env
    ).stdout.strip()


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    r = tmp_path / "repo"
    (r / "docs/research").mkdir(parents=True)
    (r / "src.py").write_text("frozen = 1\n")
    _git(r, "init", "-q")
    _git(r, "add", "-A")
    _git(r, "commit", "-q", "-m", "code")
    frozen = _git(r, "rev-parse", "HEAD")
    out, ledger, key = tmp_path / "out", tmp_path / "ledger", tmp_path / "key.bin"
    key.write_bytes(b"\0" * 32)  # never read by the preflight
    rec = {
        "decision": "D-99",
        "gate": "PC-G4",
        "frozen_code_commit": frozen,
        "approved_by": "owner",
        "approved_at": "2026-12-13T00:00:00Z",
        "output": str(out.resolve()),
        "ledger": str(ledger.resolve()),
        "workers": 4,
        "settings": run.REGISTERED_SETTINGS,
    }
    (r / run.APPROVAL_RECORD).write_text(json.dumps(rec))
    (r / run.REGISTER).write_text(
        f"| D-99 | PC-G4 execution approved at `{frozen[:7]}` | **Decided 2026-12-13** |\n"
    )
    _git(r, "add", "-A")
    _git(r, "commit", "-q", "-m", "approval")
    monkeypatch.setattr(run, "ROOT", r)
    monkeypatch.setenv("PUMPGUARD_EVAL_KEY_FILE", str(key))
    return {"repo": r, "frozen": frozen, "out": out, "ledger": ledger, "rec": rec}


def _args(ctx: dict[str, Any], **kw: Any) -> argparse.Namespace:
    base = {
        "approval": "D-99",
        "n_boot": 20000,
        "ledger": ctx["ledger"],
        "out": ctx["out"],
        "workers": 4,
    }
    return argparse.Namespace(**{**base, **kw})


def test_preflight_passes_for_a_valid_approval(repo) -> None:  # noqa: ANN001
    res = run.registered_preflight(_args(repo))
    assert res["frozen_code_commit"] == repo["frozen"]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"approval": None}, "needs --approval"),
        ({"approval": "D-98"}, "does not approve"),
        ({"n_boot": 2000}, "20000"),
        ({"ledger": None}, "--ledger"),
        ({"workers": 2}, "differ from the approval record"),
    ],
)
def test_preflight_refuses_bad_arguments(repo, change, message) -> None:  # noqa: ANN001
    with pytest.raises(SystemExit, match=message):
        run.registered_preflight(_args(repo, **change))


def _recommit(ctx: dict[str, Any], rel: str, text: str) -> None:
    (ctx["repo"] / rel).write_text(text)
    _git(ctx["repo"], "add", "-A")
    _git(ctx["repo"], "commit", "-q", "-m", "change")


def test_preflight_refuses_untracked_files(repo) -> None:  # noqa: ANN001
    (repo["repo"] / "stray.txt").write_text("x")
    with pytest.raises(SystemExit, match="clean checkout"):
        run.registered_preflight(_args(repo))


def test_preflight_refuses_code_changes_after_the_frozen_commit(repo) -> None:  # noqa: ANN001
    _recommit(repo, "src.py", "frozen = 2\n")
    with pytest.raises(SystemExit, match="more than the approval files"):
        run.registered_preflight(_args(repo))


def test_preflight_refuses_register_without_decided_row(repo) -> None:  # noqa: ANN001
    _recommit(repo, run.REGISTER, "| D-99 | PC-G4 | **Proposed** |\n")
    with pytest.raises(SystemExit, match="Decided row"):
        run.registered_preflight(_args(repo))


def test_preflight_refuses_changed_settings(repo) -> None:  # noqa: ANN001
    rec = dict(repo["rec"], settings=dict(run.REGISTERED_SETTINGS, n_boot=2000))
    _recommit(repo, run.APPROVAL_RECORD, json.dumps(rec))
    with pytest.raises(SystemExit, match="settings differ"):
        run.registered_preflight(_args(repo))


def test_preflight_refuses_paths_inside_the_repository(repo, monkeypatch) -> None:  # noqa: ANN001
    inside = repo["repo"] / "key.bin"
    monkeypatch.setenv("PUMPGUARD_EVAL_KEY_FILE", str(inside))
    with pytest.raises(SystemExit, match="outside the repository"):
        run.registered_preflight(_args(repo))


def test_preflight_refuses_a_nonempty_output(repo) -> None:  # noqa: ANN001
    repo["out"].mkdir()
    (repo["out"] / "x").write_text("x")
    with pytest.raises(SystemExit, match="empty output"):
        run.registered_preflight(_args(repo))


def test_single_run_ledger_refuses_a_second_initiation(tmp_path: Path) -> None:
    path = run.initiate(tmp_path / "ledger", {"gate": "PC-G4"})
    assert json.loads(path.read_text())["gate"] == "PC-G4"
    with pytest.raises(SystemExit, match="already initiated"):
        run.initiate(tmp_path / "ledger", {"gate": "PC-G4", "output": "elsewhere"})


def test_registered_settings_carry_the_frozen_addendum() -> None:
    s = run.REGISTERED_SETTINGS
    assert s["boot_seed"] == 20261219
    assert s["arms"] == ["A-def", "A-match", "A-def+CAND-2", "A-def+CAND-5", "A-orc"]
    assert s["addendum"] == [
        ["CAND-2", "A-def", "P2", "wear_mae_wref", "decrease", 0.01],
        ["CAND-5", "A-def", "B2", "finite_coverage", "increase", 0.03],
    ]
    assert run.APPROVAL_RECORD.endswith("pc-g4-execution-approval.json")


def test_preflight_refuses_a_pc_g3_approval_record(repo) -> None:  # noqa: ANN001
    rec = dict(repo["rec"], gate="PC-G3")
    _recommit(repo, run.APPROVAL_RECORD, json.dumps(rec))
    with pytest.raises(SystemExit, match="does not approve"):
        run.registered_preflight(_args(repo))
