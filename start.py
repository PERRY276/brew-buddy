"""Single-command cross-platform runner that checks all suites and launches Daily Brew."""

import argparse
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT_DIR = Path(__file__).resolve().parent


def check_environment() -> None:
    print("[1/4] Checking Python & dependencies...")
    if sys.version_info < (3, 10):
        raise SystemExit("Python 3.10+ is required.")
    missing = [pkg for pkg in ("dotenv", "google.genai", "pytest") if importlib.util.find_spec(pkg) is None]
    if missing:
        raise SystemExit(
            f"Missing Python packages: {', '.join(missing)}. Run: pip install -r requirements.txt"
        )
    print(f"  OK: Python {sys.version.split()[0]} with dotenv, google-genai, pytest")


def verify_part_a_assets() -> None:
    print("[2/4] Validating Part A JSON configs & JS syntax...")
    part_a = ROOT_DIR / "part_a_product_page"
    json_files = [
        part_a / "data" / "catalog.json",
        part_a / "data" / "classic_cold_brew.json",
        part_a / "data" / "hazelnut_cold_brew.json",
        part_a / "config" / "offers.json",
    ]
    for path in json_files:
        with open(path, encoding="utf-8") as f:
            json.load(f)

    if shutil.which("node"):
        for js_file in (
            part_a / "app.js",
            ROOT_DIR / "part_b_brew_buddy" / "web" / "app.js",
            ROOT_DIR / "part_c_support_tool" / "static" / "app.js",
            ROOT_DIR / "shared" / "table_slider.js",
        ):
            subprocess.run(["node", "--check", str(js_file)], check=True)
    print("  OK: Part A JSON files and frontend scripts valid")


def run_pytest_suites() -> None:
    print("[3/4] Running Part B and Part C pytest suites...")
    cmd = [
        sys.executable,
        "-m",
        "pytest",
        str(ROOT_DIR / "part_b_brew_buddy" / "test_brew_buddy.py"),
        str(ROOT_DIR / "part_c_support_tool" / "test_support_tool.py"),
        "-v",
    ]
    subprocess.run(cmd, cwd=str(ROOT_DIR), check=True)


def run_offline_part_b_smoke() -> None:
    print("[4/4] Running offline Part B smoke check (MOCK_LLM=1)...")
    env = os.environ.copy()
    env["MOCK_LLM"] = "1"
    part_b_dir = ROOT_DIR / "part_b_brew_buddy"
    smoke_code = (
        "import baseline, brew_buddy; "
        "b = baseline.answer('How do I make cold brew at home?'); "
        "m = brew_buddy.answer('How do I make cold brew at home?', use_cache=False); "
        "s = brew_buddy.answer('My order hasn\\'t arrived yet, where is it?', use_cache=False); "
        "o = brew_buddy.answer('Who won the IPL?', use_cache=False); "
        "assert b['input_tokens'] > m['input_tokens']; "
        "assert s['input_tokens'] == 0 and o['input_tokens'] == 0; "
        "print(f'  OK: baseline_in={b[\"input_tokens\"]} -> mine_in={m[\"input_tokens\"]}, skip=0, barrier=0')"
    )
    subprocess.run([sys.executable, "-c", smoke_code], cwd=str(part_b_dir), env=env, check=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify all Daily Brew suites and launch unified server")
    parser.add_argument("--check-only", action="store_true", help="Run all checks and exit without starting server")
    parser.add_argument("--skip-tests", action="store_true", help="Skip test suites and start server immediately")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8000, help="Bind port (default: 8000)")
    args = parser.parse_args()

    check_environment()
    if not args.skip_tests:
        verify_part_a_assets()
        run_pytest_suites()
        run_offline_part_b_smoke()

    if args.check_only:
        print("\nAll checks passed!")
        return

    from app import run_unified_server
    run_unified_server(host=args.host, port=args.port)


if __name__ == "__main__":
    main()
