#!/usr/bin/env python3
"""Generate a grape CLI contract snapshot (JSON) from `grape commands` + per-command `--help`.

The snapshot is the comparison baseline used by scripts/check_grape_cli_drift.py.
Regenerate whenever the grape CLI contract is upgraded (`grape refresh` / new CLI version):

    python3 scripts/gen_grape_cli_contract.py [--out tools/contract/grape_cli_contract.json]

No tokens are read, stored, or logged: only local `--help` output is collected.
"""
from __future__ import annotations

import argparse
import datetime
import json
import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = REPO_ROOT / "tools" / "contract" / "grape_cli_contract.json"

# Commands that exist in the CLI but are local utilities / passthrough, not contract endpoints.
BUILTIN_PASSTHROUGH = {
    # top-level word -> description of semantics (documented in the snapshot)
    "commands": "local utility: list/filter contract commands (trailing args = pattern)",
    "refresh": "local utility: force re-fetch contract (no args)",
    "git": "local passthrough: any native git command (args unchecked)",
}

# Global options accepted before the command path (from `grape --help`).
GLOBAL_OPTIONS = {
    "--token": "value",
    "--grape-api-token": "value",
    "--grape_api_token": "value",
    "--base-url": "value",
    "--timeout": "value",
    "-v": "flag",
    "--version": "flag",
    "-h": "flag",
    "--help": "flag",
}

VALUE_TYPE_RE = re.compile(r"^(TEXT|INTEGER|FLOAT|NUMBER|PATH|CHOICE)$", re.IGNORECASE)
OPTION_LINE_RE = re.compile(r"^\s{2,}(-{1,2}[\w][\w,-]*)")
BODY_FIELDS_RE = re.compile(r"Body fields:\s*(.*?)(?:Long JSON|$)", re.S)
FIELD_ITEM_RE = re.compile(r"([A-Za-z_][\w]*)\s*(\*?)\s*\(([^)]*)\)")
BODY_TAG_RE = re.compile(r"body:\s*(yes|no)")


def run_cli(args: list[str]) -> str:
    proc = subprocess.run(["grape", *args], capture_output=True, text=True, timeout=60)
    if proc.returncode != 0:
        raise RuntimeError(f"grape {' '.join(args)} failed rc={proc.returncode}: {proc.stderr.strip()[:400]}")
    return proc.stdout


def cli_version() -> str:
    return run_cli(["--version"]).strip()


def list_commands() -> list[str]:
    out = run_cli(["commands"])
    cmds = []
    for line in out.splitlines():
        line = line.strip()
        if not line or line.startswith("hint:") or line.startswith("Usage"):
            continue
        if re.fullmatch(r"[\w][\w-]*(\s+[\w][\w-]*)*", line):
            cmds.append(line)  # path after the executable (note: `grape auth ...` group is literally named "grape")
    if not cmds:
        raise RuntimeError("`grape commands` returned no parsable commands")
    # The CLI injects this local polling command after loading the API schema.
    if "tasks current" in cmds and "tasks wait" not in cmds:
        cmds.append("tasks wait")
    return cmds


def parse_help(cmd: str) -> dict:
    """Parse `grape <cmd> --help` into options + body field info."""
    text = run_cli([*cmd.split(), "--help"])
    # options
    options: dict[str, dict] = {}
    in_options = False
    for line in text.splitlines():
        if line.strip() == "Options:":
            in_options = True
            continue
        if not in_options:
            continue
        m = OPTION_LINE_RE.match(line)
        if not m:
            continue  # wrapped help continuation
        # e.g. "  --token, --grape-api-token, --grape_api_token TEXT   help..."
        rest = line.strip()
        names_part = rest.split()[0]
        names = [n.strip() for n in names_part.split(",") if n.strip()]
        tail_tokens = rest.split()[1:]
        takes_value = bool(tail_tokens) and bool(VALUE_TYPE_RE.match(tail_tokens[0]))
        for n in names:
            options[n] = {"value": takes_value}
    # body fields
    body_fields: list[dict] = []
    m = BODY_FIELDS_RE.search(text)
    if m:
        for name, star, _typ in FIELD_ITEM_RE.findall(m.group(1)):
            body_fields.append({"name": name, "required": bool(star)})
    body_tag = BODY_TAG_RE.search(text)
    has_body = bool(body_tag and body_tag.group(1).lower() == "yes")
    return {
        "options": options,
        "body": "yes" if has_body else "no",
        "body_fields": body_fields,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()

    version = cli_version()
    commands = list_commands()
    snapshot = {
        "cli_version": version,
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "source": "grape commands + <cmd> --help (local executable surface)",
        "builtin_passthrough": BUILTIN_PASSTHROUGH,
        "global_options": GLOBAL_OPTIONS,
        "commands": {},
    }
    for cmd in commands:
        snapshot["commands"][cmd] = parse_help(cmd)

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"snapshot written: {out_path} ({len(snapshot['commands'])} commands, cli {version})", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
