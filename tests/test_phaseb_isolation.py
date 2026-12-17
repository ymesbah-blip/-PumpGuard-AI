"""v0.6 Phase B: verifier independence and confidentiality controls (PB-G0a sections 6, 9).

* the B5 verifier never imports ``pumpguard`` and uses no eigenvalue or polynomial code;
* the verifier agrees with the package on a fresh synthetic suite, and fails on a tampered one;
* a runtime audit hook records every file opened by the suite and the verifier: all paths
  must lie in the repository, the Python installation or the temp directory;
* no restricted identifier appears in any tracked file or commit message (hashes only),
  except the published reference specifications cited under decision D-59 (see below).
"""

from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import site
import subprocess
import sys
import sysconfig
import tempfile
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts" / "phaseb"
VERIFIER = SCRIPTS / "verify_generic.py"
SUITE = SCRIPTS / "run_generic_suite.py"
FIXTURE = ROOT / "tests" / "data" / "phaseb_reference_values.json"

#: SHA-256 of restricted identifiers (lower case). The plain text is never committed.
RESTRICTED_SHA256 = {
    "ec98e253651ceb5697b0eb678375eaa8c005bfa4a7b1e91dd2b236c1ee9f9aaf",
    "e1be265b2986c2cb17442bfea08673461acdc012cf04eba7b5b5aaf87bd59bd7",
    "e48b77d0339e414ac742ff47901ad2f563f247f107ac004ef10ee8c7e6ef368d",
    "faf2f4b6884b10c9709a1c67f61cdd294f9b27dc91a2e4ca676463935f6511f7",
    "dce2a6065e747453d79f8775532f280f72f0629a29c1aa4028c9ce2378762e87",
    "530c4fc0e55038578184991c3f991043d4ec5bdceae63ed8f80743d313fb382d",
    "2b82ba8aab66f192f5977551a98666d1d285cf3e4b081da0ec4714c29486ac9e",
}

#: D-59: narrow exception to D-41 for one cited, published reference pump. Only these five
#: restricted identifiers (manufacturer, product line and model as printed on the public data
#: sheet, and the domain of its source URL) are allowed, and only in these files. All other
#: restricted identifiers stay forbidden everywhere. Commit messages: see below.
REFERENCE_EXCEPTION_SHA256 = {
    "530c4fc0e55038578184991c3f991043d4ec5bdceae63ed8f80743d313fb382d",
    "2b82ba8aab66f192f5977551a98666d1d285cf3e4b081da0ec4714c29486ac9e",
    "ec98e253651ceb5697b0eb678375eaa8c005bfa4a7b1e91dd2b236c1ee9f9aaf",
    "faf2f4b6884b10c9709a1c67f61cdd294f9b27dc91a2e4ca676463935f6511f7",
    "dce2a6065e747453d79f8775532f280f72f0629a29c1aa4028c9ce2378762e87",
}
REFERENCE_MODULE = "src/pumpguard/references.py"
REFERENCE_DOC_DIR = "docs/references/"
#: The single reference document (named by its directory, so this file stays clean).
REFERENCE_DOC = next(
    p.relative_to(ROOT).as_posix() for p in sorted((ROOT / REFERENCE_DOC_DIR).glob("*.md"))
)
#: Files that may carry the excepted identifiers anywhere in their text.
REFERENCE_EXCEPTION_FILES = {REFERENCE_MODULE, REFERENCE_DOC, "tests/test_references.py"}
#: Files that may carry them only in a paragraph that also links the reference document.
REFERENCE_EXCEPTION_PARAGRAPH_FILES = {"README.md", "CHANGELOG.md", "NOTICE"}


def _load(path: Path, name: str) -> Any:
    import importlib.util

    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ------------------------------------------------------------------ static independence


def test_verifier_does_not_import_pumpguard_or_polynomial_code() -> None:
    tree = ast.parse(VERIFIER.read_text(encoding="utf-8"))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            imported.add(node.module or "")
    assert not any(m.split(".")[0] == "pumpguard" for m in imported), imported
    allowed = {"__future__", "argparse", "csv", "json", "math", "sys", "fractions", "pathlib",
               "typing", "numpy"}  # fmt: skip
    assert imported <= allowed, imported - allowed
    attrs = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    forbidden = {"polynomial", "Polynomial", "roots", "linalg", "eig", "eigvals", "polyfit",
                 "polyval", "brentq", "optimize"}  # fmt: skip
    assert not attrs & forbidden, attrs & forbidden
    # numpy is used only for the registered RNG draws
    np_attrs = {
        n.attr
        for n in ast.walk(tree)
        if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "np"
    }
    assert np_attrs == {"random"}


# ------------------------------------------------------------------ agreement end to end


@pytest.fixture(scope="module")
def small_suite(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("phaseb_suite")
    res = subprocess.run(
        [sys.executable, str(SUITE), "--out", str(out), "--n", "12"],
        capture_output=True,
        text=True,
        cwd=ROOT,
    )
    assert res.returncode == 0, res.stderr
    return out


def test_verifier_agrees_with_package(small_suite: Path) -> None:
    res = subprocess.run(
        [sys.executable, str(VERIFIER), str(small_suite), "--fixture", str(FIXTURE)],
        capture_output=True,
        text=True,
    )
    assert res.returncode == 0, res.stdout + res.stderr
    report = json.loads((small_suite / "verifier_report.json").read_text(encoding="utf-8"))
    assert report["overall"] == "PASS"
    assert report["checks"]["op:category"]["checked"] == 12 * 3 * 4


@pytest.mark.parametrize("tamper", ["outcome", "flow", "parameter"])
def test_verifier_detects_a_tampered_suite(small_suite: Path, tmp_path: Path, tamper: str) -> None:
    for f in small_suite.iterdir():
        (tmp_path / f.name).write_bytes(f.read_bytes())
    doc = json.loads((tmp_path / "suite.json").read_text(encoding="utf-8"))
    if tamper == "outcome":
        doc["operating_points"][0]["outcome"] = "multiple"
    elif tamper == "flow":
        op = next(o for o in doc["operating_points"] if o["flows_m3_s"])
        op["flows_m3_s"][0] *= 1.001
    (tmp_path / "suite.json").write_text(json.dumps(doc), encoding="utf-8")
    if tamper == "parameter":
        lines = (tmp_path / "c1_parameters.csv").read_text(encoding="utf-8").splitlines()
        cells = lines[1].split(",")
        cells[6] = repr(float(cells[6]) * (1 + 1e-6))  # x_hat
        lines[1] = ",".join(cells)
        (tmp_path / "c1_parameters.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    verifier = _load(VERIFIER, "phaseb_verifier_tamper")
    assert verifier.verify(tmp_path, FIXTURE)["overall"] == "FAIL"


def test_verifier_root_search_matches_registered_cases() -> None:
    v = _load(VERIFIER, "phaseb_verifier_cases")
    for name, (outcome, _) in v.EXPECTED.items():
        if name == "R12":
            continue
        coef = {
            "R1": [0.5, -1.0], "R2": [0.08, -0.2, -1.0], "R3": [-(0.1 * 0.1002), 0.2002, -1.0],
            "R4": [-(0.1 * 0.1000005), 0.2000005, -1.0], "R5": [0.09, -0.6, 1.0],
            "R6": [1e-8, 0.0, 1.0], "R7": [-1e-8, 0.0, 1.0], "R8": [-0.027, 0.27, -0.9, 1.0],
            "R9a": [1.0, 1.0], "R9b": [1.0, -1.0], "R10": [-1.0, 0.0, -1.0], "R11": [2.0, 1.0],
            "R13": [0.5, -1.0, 0.0, 0.0], "R14": [0.7],
        }[name]  # fmt: skip
        assert v.search(coef)["outcome"] == outcome, name
    p = [3.0, -1.0, 0.5]
    assert v.search([0.0, 0.0, 0.0], p, p)["outcome"] == "coincident"


# ------------------------------------------------------------------ runtime file guard

_OPENED: list[str] = []
_ACTIVE: list[bool] = [False]


def _hook(event: str, args: tuple[Any, ...]) -> None:
    if _ACTIVE[0] and event in ("open", "os.listdir", "os.scandir") and args:
        path = args[0]
        if isinstance(path, (str, bytes, os.PathLike)):
            _OPENED.append(os.fsdecode(path))


def _allowed_roots(extra: list[Path]) -> list[str]:
    roots = {ROOT, Path(sys.prefix), Path(sys.base_prefix), Path(sys.exec_prefix),
             Path(tempfile.gettempdir()), *extra}  # fmt: skip
    for key in ("stdlib", "platstdlib", "purelib", "platlib"):
        roots.add(Path(sysconfig.get_paths()[key]))
    for p in [*site.getsitepackages(), site.getusersitepackages()]:
        roots.add(Path(p))
    return [str(r.resolve()) for r in roots]


def test_suite_and_verifier_open_no_file_outside_allowed_roots(tmp_path: Path) -> None:
    sys.addaudithook(_hook)  # hooks cannot be removed; it is inert while inactive
    suite = _load(SUITE, "phaseb_suite_guard")
    verifier = _load(VERIFIER, "phaseb_verifier_guard")
    _OPENED.clear()
    _ACTIVE[0] = True
    try:
        assert suite.main(["--out", str(tmp_path / "s"), "--n", "4"]) == 0
        assert verifier.main([str(tmp_path / "s"), "--fixture", str(FIXTURE)]) == 0
    finally:
        _ACTIVE[0] = False
    assert _OPENED, "the audit hook recorded nothing"
    roots = _allowed_roots([tmp_path])
    outside = []
    for p in set(_OPENED):
        if p.startswith(("/dev/", "/proc/self/")) or p.isdigit():
            continue  # file descriptors and process-local pseudo files
        full = str(Path(p).resolve()) if os.path.isabs(p) else str((Path.cwd() / p).resolve())
        if not any(full == r or full.startswith(r + os.sep) for r in roots):
            outside.append(full)
    assert not outside, sorted(outside)
    assert not any("project-files" in p for p in _OPENED)


# ------------------------------------------------------------------ history guard


def _tracked_files() -> list[Path]:
    try:
        out = subprocess.run(
            ["git", "ls-files", "-z"], capture_output=True, check=True, cwd=ROOT
        ).stdout.decode()
        return [ROOT / f for f in out.split("\0") if f]
    except (OSError, subprocess.CalledProcessError):
        skip = {".git", ".venv", "outputs", "__pycache__", "node_modules", ".pytest_cache"}
        return [p for p in ROOT.rglob("*") if p.is_file() and not skip & set(p.parts)]


def _hits(text: str) -> set[str]:
    words = {w.lower() for w in re.findall(r"[A-Za-z0-9]+", text)}
    return {w for w in words if hashlib.sha256(w.encode()).hexdigest() in RESTRICTED_SHA256}


def _sha(word: str) -> str:
    return hashlib.sha256(word.encode()).hexdigest()


def _paragraphs(text: str) -> list[str]:
    """Blank-line separated blocks; a heading line belongs to the block that follows it."""
    blocks: list[str] = []
    pending = ""
    for block in re.split(r"\n\s*\n", text):
        if re.fullmatch(r"\s*#+ .*", block.strip()):
            pending += block + "\n"
            continue
        blocks.append(pending + block)
        pending = ""
    if pending:
        blocks.append(pending)
    return blocks


def _disallowed_hits(rel: str, text: str) -> set[str]:
    found = _hits(text)
    excepted = {w for w in found if _sha(w) in REFERENCE_EXCEPTION_SHA256}
    if rel in REFERENCE_EXCEPTION_FILES:
        return found - excepted
    if rel in REFERENCE_EXCEPTION_PARAGRAPH_FILES:
        bad = found - excepted
        for block in _paragraphs(text):
            if _hits(block) & excepted and REFERENCE_DOC not in block:
                bad |= _hits(block) & excepted
        return bad
    return found


def test_no_restricted_identifier_in_tracked_files() -> None:
    hits: dict[str, set[str]] = {}
    for path in _tracked_files():
        if not path.is_file() or path.suffix in {".gz", ".png", ".jpg", ".pdf", ".npz", ".zip"}:
            continue
        rel = path.relative_to(ROOT).as_posix()
        text = path.read_bytes().decode("utf-8", errors="ignore")
        found = _disallowed_hits(rel, text)
        if found:
            hits[rel] = {h[:2] + "…" for h in found}
    assert not hits, hits


def test_no_restricted_identifier_in_tracked_paths() -> None:
    allowed = REFERENCE_EXCEPTION_FILES | REFERENCE_EXCEPTION_PARAGRAPH_FILES
    bad = [
        p.relative_to(ROOT).as_posix()
        for p in _tracked_files()
        if p.relative_to(ROOT).as_posix() not in allowed and _hits(p.relative_to(ROOT).as_posix())
    ]
    assert not bad, len(bad)


def test_reference_exception_is_narrow() -> None:
    """D-59: the exception covers the cited specification values and nothing else."""
    assert REFERENCE_EXCEPTION_SHA256 < RESTRICTED_SHA256
    assert len(REFERENCE_EXCEPTION_SHA256) == 5
    assert len(list((ROOT / REFERENCE_DOC_DIR).iterdir())) == 1
    # the exception does not reach Phase B code, fixtures or evidence
    phase_b = [*SCRIPTS.rglob("*"), FIXTURE, *(ROOT / "docs" / "results" / "phase-b").rglob("*")]
    for name in ("synthetic_curves.py", "stage_domains.py", "operating_roots.py", "hydraulics.py"):
        phase_b.append(ROOT / "src" / "pumpguard" / name)
    for path in phase_b:
        if path.is_file() and path.suffix not in {".gz", ".png", ".npz", ".zip"}:
            text = path.read_bytes().decode("utf-8", errors="ignore")
            assert not _hits(text), path.relative_to(ROOT)
            # distinctive printed BEP values of the reference
            assert not re.search(r"(?<![\d.])(1,?650|55\.8|56\.4)(?![\d])", text), path
    # no package or script module uses the reference values
    users = [
        p.relative_to(ROOT).as_posix()
        for p in [*(ROOT / "src").rglob("*.py"), *(ROOT / "scripts").rglob("*.py")]
        if p.relative_to(ROOT).as_posix() != REFERENCE_MODULE
        and re.search(r"\breferences\b\s+import|pumpguard\.references", p.read_text("utf-8"))
    ]
    assert users == [], users
    # published scalars and ranges only: no curve, table or digitised point list
    import dataclasses

    from pumpguard import references

    specs = [
        v for v in vars(references).values() if isinstance(v, references.ManufacturerStageSpec)
    ]
    assert len(specs) == 1  # one cited reference pump; a second needs its own decision
    for field in dataclasses.fields(references.ManufacturerStageSpec):
        value = getattr(specs[0], field.name)
        if isinstance(value, tuple):
            assert len(value) == 2, field.name
            assert all(isinstance(v, float) for v in value), field.name
        else:
            assert isinstance(value, (str, int, float)), field.name
    module_text = (ROOT / REFERENCE_MODULE).read_text("utf-8")
    assert "digitis" not in module_text.lower()
    assert "digitiz" not in module_text.lower()
    assert len(re.findall(r"\d+\.\d+|\d{3,}", module_text)) < 60


#: D-59: the first commit of the reference-pump pull request names the cited pump in its
#: message; it was written before D-59 and is kept (no history rewrite). That one message may
#: carry the excepted identifiers only. Every other commit message stays fully guarded.
REFERENCE_EXCEPTION_COMMITS = {"93fbbe7a6e7e29b4c56730f5eb37e6bd54618c92"}


def test_no_restricted_identifier_in_commit_messages() -> None:
    try:
        log = subprocess.run(
            ["git", "log", "--all", "--format=%H%n%B%x00"],
            capture_output=True,
            check=True,
            cwd=ROOT,
        ).stdout.decode("utf-8", errors="ignore")
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("git history not available")
    bad: dict[str, set[str]] = {}
    for entry in log.split("\0"):
        sha, _, message = entry.strip().partition("\n")
        found = _hits(message)
        if sha in REFERENCE_EXCEPTION_COMMITS:
            found = {w for w in found if _sha(w) not in REFERENCE_EXCEPTION_SHA256}
        if found:
            bad[sha[:7]] = {h[:2] + "…" for h in found}
    assert not bad, bad
