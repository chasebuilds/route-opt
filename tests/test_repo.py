"""Repository hygiene."""

import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEXT_SUFFIXES = {".py", ".md", ".toml", ".json", ".csv", ".yml", ".yaml", ".html", ".txt", ".cfg", ".geojson", ""}
SKIP_DIRS = {"venv", ".venv", "build", "dist", "__pycache__", "node_modules"}


def text_files():
    for p in ROOT.rglob("*"):
        rel = p.relative_to(ROOT).parts
        if any(part in SKIP_DIRS or part.endswith(".egg-info") for part in rel):
            continue
        if any(part.startswith(".") and part != ".github" for part in rel[:-1]):
            continue
        if p.is_file() and (p.suffix.lower() in TEXT_SUFFIXES or p.name.startswith(".git")):
            yield p


def test_no_em_dash_anywhere():
    dash = chr(0x2014)
    hits = [str(p.relative_to(ROOT)) for p in text_files() if dash in p.read_text(encoding="utf-8", errors="ignore")]
    assert hits == []


def test_scan_sees_files():
    names = {p.name for p in text_files()}
    assert {"README.md", "pyproject.toml", "ci.yml", "cli.py"} <= names


def test_pyproject_conventions():
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert data["tool"]["pytest"]["ini_options"]["pythonpath"] == ["src"]
    assert data["project"]["dependencies"] == []
    assert data["project"]["scripts"]["route-opt"] == "route_opt.cli:main"
    assert {"pytest", "ruff"} <= {d.split(">")[0].split("=")[0] for d in data["project"]["optional-dependencies"]["dev"]}


def test_no_dollar_in_filenames():
    assert [p for p in ROOT.rglob("*") if "$" in p.name] == []


def test_runtime_imports_are_stdlib_only():
    import sys
    allowed = set(sys.stdlib_module_names) | {"route_opt"}
    for p in (ROOT / "src" / "route_opt").glob("*.py"):
        for line in p.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if s.startswith("import ") or (s.startswith("from ") and " import " in s and not s.startswith("from .")):
                mod = s.split()[1].split(".")[0]
                assert mod in allowed or mod == "__future__", f"{p.name}: {s}"
