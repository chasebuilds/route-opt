import json
import subprocess
import sys

import pytest

from route_opt.cli import main


def test_solve_text(examples, capsys):
    assert main(["solve", str(examples / "small.toml"), "--iterations", "200"]) == 0
    out = capsys.readouterr().out
    assert "No violations." in out and "VAN-1" in out


@pytest.mark.parametrize("fmt", ["json", "csv", "md", "geojson", "html", "text"])
def test_solve_formats_to_file(examples, tmp_path, fmt):
    out = tmp_path / f"plan.{fmt}"
    assert main(["solve", str(examples / "csv"), "--format", fmt, "-o", str(out), "--iterations", "100"]) == 0
    assert out.stat().st_size > 100


def test_solve_then_check_roundtrip(examples, tmp_path, capsys):
    plan = tmp_path / "plan.json"
    assert main(["solve", str(examples / "small.toml"), "--format", "json", "-o", str(plan), "--iterations", "200"]) == 0
    assert main(["check", str(examples / "small.toml"), str(plan)]) == 0
    assert "No violations." in capsys.readouterr().out


def test_check_broken_plan(examples, capsys):
    assert main(["check", str(examples / "small.toml"), str(examples / "plan-broken.json")]) == 1
    out = capsys.readouterr().out
    assert "capacity" in out and "violation" in out


def test_check_missing_required_stop(examples, tmp_path):
    p = tmp_path / "p.json"
    p.write_text(json.dumps({"routes": [{"vehicle": "VAN-1", "stops": ["A1"]}]}))
    assert main(["check", str(examples / "small.toml"), str(p), "--format", "json", "-o", str(tmp_path / "o.json")]) == 1
    d = json.loads((tmp_path / "o.json").read_text())
    assert any("required stop not visited" in v for v in d["violations"])


def test_check_unknown_ids(examples, tmp_path, capsys):
    p = tmp_path / "p.json"
    p.write_text(json.dumps({"routes": [{"vehicle": "NOPE", "stops": []}]}))
    assert main(["check", str(examples / "small.toml"), str(p)]) == 2
    assert "unknown vehicle" in capsys.readouterr().err


def test_compare(examples, capsys):
    assert main(["compare", str(examples / "small.toml"), "--iterations", "100"]) == 0
    out = capsys.readouterr().out
    assert "late acceptance" in out and "simulated annealing" in out


def test_compare_json(examples, capsys):
    assert main(["compare", str(examples / "matrix" / "instance.json"), "--iterations", "50", "--format", "json"]) == 0
    rows = json.loads(capsys.readouterr().out)
    assert len(rows) == 6 and all(r["unassigned"] == 0 for r in rows)


def test_bench_quick(capsys):
    assert main(["bench", "--quick", "--iterations", "300"]) == 0
    out = capsys.readouterr().out
    assert "tiny-r6" in out and "0.00%" in out and "unknown" in out


def test_demo_writes_everything(tmp_path, capsys):
    assert main(["demo", "--out", str(tmp_path / "d"), "--iterations", "200"]) == 0
    names = {p.name for p in (tmp_path / "d").iterdir()}
    assert names == {"demo-instance.json", "plan.txt", "plan.json", "routes.csv", "plan.md", "plan.geojson", "report.html"}
    # the demo has 2 required stops that cannot be served, so check reports them
    assert main(["check", str(tmp_path / "d" / "demo-instance.json"), str(tmp_path / "d" / "plan.json")]) == 1


def test_strict_exit_code(tmp_path):
    inst = tmp_path / "i.json"
    inst.write_text(json.dumps({"depots": [{"id": "D", "lat": 37.2, "lon": -101.4}],
                                "stops": [{"id": "S", "lat": 37.21, "lon": -101.41, "demand": 50}],
                                "vehicles": [{"id": "V", "depot": "D", "capacity": 5, "shift_start": "07:00",
                                              "shift_end": "15:00"}]}))
    assert main(["solve", str(inst), "--strict", "-o", str(tmp_path / "o.txt")]) == 3
    assert main(["solve", str(inst), "-o", str(tmp_path / "o.txt")]) == 0


def test_bad_input_exit_2(tmp_path, capsys):
    assert main(["solve", str(tmp_path / "missing.json")]) == 2
    assert "error" in capsys.readouterr().err


def test_module_entry_point_help():
    r = subprocess.run([sys.executable, "-m", "route_opt", "--help"], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0
    for cmd in ("solve", "check", "compare", "bench", "demo"):
        assert cmd in r.stdout
