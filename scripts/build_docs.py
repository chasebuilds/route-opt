"""Rebuild docs/example-report.html, examples/demo.json and (optionally) the docs/*.png screenshots.

    python scripts/build_docs.py
    python scripts/build_docs.py --screenshots --edge "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe" \
        --profile-dir /tmp/edge-profile

Screenshots use headless Edge (or Chrome) with reduced motion forced, so the view
animation does not blur the capture. Not part of the test suite.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from route_opt.api import solve  # noqa: E402
from route_opt.generate import demo_instance  # noqa: E402
from route_opt.html_report import render_html  # noqa: E402
from route_opt.loader import instance_to_dict  # noqa: E402

SHOTS = [  # (file, hash, window size)
    ("overview-light.png", "overview+light", "1280,1180"),
    ("overview-dark.png", "overview+dark", "1280,1180"),
    ("timeline-light.png", "timeline+light", "1280,1000"),
    ("routes-dark.png", "routes+dark", "1280,1100"),
]


def build_report() -> Path:
    inst = demo_instance()
    plan = solve(inst, iterations=3000, seed=0)
    (ROOT / "docs").mkdir(exist_ok=True)
    out = ROOT / "docs" / "example-report.html"
    out.write_text(render_html(plan, title="route-opt example report"), encoding="utf-8", newline="\n")
    (ROOT / "examples" / "demo.json").write_text(json.dumps(instance_to_dict(inst), indent=2) + "\n",
                                                 encoding="utf-8", newline="\n")
    return out


def screenshots(report: Path, edge: str, profile_dir: Path) -> None:
    for name, frag, size in SHOTS:
        target = ROOT / "docs" / name
        cmd = [edge, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-prefers-reduced-motion",
               "--no-first-run", "--no-default-browser-check", f"--user-data-dir={profile_dir}",
               f"--window-size={size}", "--virtual-time-budget=4000", f"--screenshot={target}",
               report.resolve().as_uri() + "#" + frag]
        subprocess.run(cmd, check=True, timeout=120, capture_output=True)
        print("wrote", target.relative_to(ROOT))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--screenshots", action="store_true")
    ap.add_argument("--edge", default="C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe")
    ap.add_argument("--profile-dir", type=Path, default=None, help="throwaway browser profile folder")
    a = ap.parse_args()
    report = build_report()
    print("wrote", report.relative_to(ROOT))
    if a.screenshots:
        if a.profile_dir is None:
            ap.error("--screenshots needs --profile-dir (a throwaway folder outside the repo)")
        a.profile_dir.mkdir(parents=True, exist_ok=True)
        screenshots(report, a.edge, a.profile_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
