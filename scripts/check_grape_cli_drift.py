#!/usr/bin/env python3
"""Check runbook command examples in skills/**/references/*.md against the grape CLI contract snapshot.

Detects documentation drift ("docs say A, CLI supports B"):
  1. unknown command path          e.g. `grape issues get ...` (issues group has no `get`)
  2. unknown option                e.g. `grape issues list --state all` (issues group uses --status; #154)
                                   e.g. `grape feedback submit --category ...` (only --json is accepted; #157)
  3. option value missing          e.g. `--owner` with nothing after it
  4. unexpected positional argument after a full command path
  5. `--json` request body unknown top-level fields (coarse check, skips placeholders/@file.json)

Extraction scope:
  - fenced code blocks: every logical line starting with `grape ` (trailing `\\` continuations joined)
  - inline backtick spans: `grape ...` plus bare command mentions whose first token is a known
    grape command group (e.g. `issues list --state all`) — this is where #154 lives

Usage:
    python3 scripts/check_grape_cli_drift.py                 # full scan, exit 1 on drift (CI mode)
    python3 scripts/check_grape_cli_drift.py --report-only   # print report, always exit 0
    python3 scripts/check_grape_cli_drift.py --regen         # refresh snapshot first (needs grape CLI)

Report format: `path:line: [kind] message` (file:line level localization, as required by the spec).
"""
from __future__ import annotations

import argparse
import json
import re
import shlex
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONTRACT = REPO_ROOT / "tools" / "contract" / "grape_cli_contract.json"
DEFAULT_SCAN_ROOT = REPO_ROOT / "skills"
GEN_SCRIPT = REPO_ROOT / "scripts" / "gen_grape_cli_contract.py"

FENCE_RE = re.compile(r"^(\s*)(```+|~~~+)\s*\S*\s*$")
INLINE_CODE_RE = re.compile(r"`([^`\n]+)`")
SHELL_NOISE_RE = re.compile(r"[;&|]{1,2}| / ")
PLACEHOLDER_VALUE_RE = re.compile(r"^[\$\{\@]")
TOP_LEVEL_GROUPS_EXCLUDE = {"git"}  # `grape git` = native git passthrough; bare `git ...` is not grape
# meta-syntax tokens (doc placeholders, never real invocations): `grape <group> --help`, `grape api ...`
META_TOKEN_RE = re.compile(r"^(<.*>|\[.*\]|\.\.\.*|…|\$\.\.\.)$")
# slash-joined verb lists in prose (`grape issues detail/list/pipeline`) are group references, not invocations
SLASH_LIST_RE = re.compile(r"\w+/\w+")
# shell pipeline / redirect operators: validation stops at the first one (only the grape part is checked)
SHELL_OPERATOR_RE = re.compile(r"^(\||\|\||&&|;|\d*>&?\d*|\d*[<>]{1,2}&?\S*)$")


class Drift:
    __slots__ = ("path", "line", "kind", "message")

    def __init__(self, path: Path, line: int, kind: str, message: str):
        self.path, self.line, self.kind, self.message = path, line, kind, message

    def __str__(self) -> str:
        return f"{self.path}:{self.line}: [{self.kind}] {self.message}"


def load_contract(path: Path) -> dict:
    if not path.exists():
        raise SystemExit(f"contract snapshot not found: {path} (run scripts/gen_grape_cli_contract.py first)")
    return json.loads(path.read_text(encoding="utf-8"))


# ---------------------------------------------------------------- extraction

def iter_reference_files(root: Path):
    yield from sorted(root.glob("*/**/references/*.md"))


def join_continuations(lines: list[tuple[int, str]]) -> list[tuple[int, str]]:
    """Join physical lines ending with `\\` into logical lines, keeping the first line number."""
    out: list[tuple[int, str]] = []
    i = 0
    while i < len(lines):
        line_no, text = lines[i]
        while text.rstrip().endswith("\\") and i + 1 < len(lines):
            text = text.rstrip()[:-1].rstrip() + " " + lines[i + 1][1].strip()
            i += 1
        out.append((line_no, text))
        i += 1
    return out


def looks_like_meta_syntax(tokens: list[str]) -> bool:
    """Skip doc meta-syntax (`grape <group> <verb> --help`, `grape commands <pattern>`) — not real invocations.

    Only the command-path region (tokens before the first `--option`) is inspected, so
    option values like `feat/issue-199` or `owner/repo` never cause a skip.
    """
    path_tokens = []
    for t in tokens:
        if t.startswith("--") or t.startswith("-") and len(t) > 1:
            break
        path_tokens.append(t)
    return any(META_TOKEN_RE.match(t) for t in path_tokens) or any(SLASH_LIST_RE.search(t) for t in path_tokens)


def command_candidates_from_code_block(lines: list[tuple[int, str]]):
    """Yield (line_no, command_text) for logical lines starting with `grape `."""
    for line_no, text in join_continuations(lines):
        stripped = text.strip()
        if not stripped or stripped.startswith("#"):
            continue  # comments / blank are noise
        if stripped.startswith("> "):
            stripped = stripped[2:].strip()  # quoted command line inside a blockquote
        if stripped.startswith("grape ") or stripped == "grape":
            toks = stripped.split()
            if not looks_like_meta_syntax(toks[1:]):
                yield line_no, stripped


def command_candidates_from_inline(doc_lines: list[tuple[int, str]], known_groups: set[str]):
    """Yield (line_no, command_text) for inline backtick command mentions.

    Covers both `grape ...` spans and bare mentions like `issues list --state all` whose
    first token is a grape command group (this is where issue #154's drift lives).
    Meta-syntax spans (placeholders like `<group>`, `[pattern]`, `...`) are skipped.
    """
    for line_no, raw in doc_lines:
        if raw.strip().startswith("#"):  # markdown headings, not shell comments
            continue
        for span in INLINE_CODE_RE.findall(raw):
            for piece in SHELL_NOISE_RE.split(span):
                piece = piece.strip()
                if not piece:
                    continue
                tokens = piece.split()
                if looks_like_meta_syntax(tokens):
                    continue
                if piece.startswith("grape ") or piece == "grape":
                    yield line_no, piece
                elif tokens and tokens[0] in known_groups and tokens[0] not in TOP_LEVEL_GROUPS_EXCLUDE:
                    # bare mention of a contract command group; validate only the grape-shaped head
                    yield line_no, "grape " + piece


def extract_candidates(path: Path, known_groups: set[str]):
    """Extract (line_no, command_text, source) from one markdown file (absolute line numbers)."""
    raw_lines = [(i, l) for i, l in enumerate(path.read_text(encoding="utf-8").splitlines(keepends=True), start=1)]
    candidates: list[tuple[int, str, str]] = []
    fence: str | None = None
    block: list[tuple[int, str]] = []
    doc_lines: list[tuple[int, str]] = []

    quote_prefix = re.compile(r"^(?:[ ]{0,3}>[ \t]?)+")
    quoted = False
    for line_no, raw in raw_lines:
        # Remove Markdown markers before joining continued shell commands.
        # Preserve ordinary shell redirection inside unquoted fences.
        prefix = quote_prefix.match(raw)
        if prefix and (fence is None or quoted):
            raw = raw[prefix.end():]
        elif quoted and fence is not None:
            # Leaving a blockquote implicitly closes its fenced code block.
            candidates.extend((ln, t, "code") for ln, t in command_candidates_from_code_block(block))
            fence, block, quoted = None, [], False
        m = FENCE_RE.match(raw)
        if m and (fence is None or raw.strip().startswith(fence)):
            if fence is None:
                quoted = bool(prefix)
                fence = m.group(2)[:3]
                block = []
            else:
                candidates.extend((ln, t, "code") for ln, t in command_candidates_from_code_block(block))
                fence = None
                block = []
            continue
        if fence is not None:
            block.append((line_no, raw))
        else:
            doc_lines.append((line_no, raw))
    if fence is not None and block:  # unterminated fence: still process
        candidates.extend((ln, t, "code") for ln, t in command_candidates_from_code_block(block))

    candidates.extend((ln, t, "inline") for ln, t in command_candidates_from_inline(doc_lines, known_groups))
    return candidates


# ---------------------------------------------------------------- validation

def tokenize(command_text: str) -> list[str] | None:
    try:
        # comments strip trailing `# comment` doc noise; punctuation_chars splits `;|&` into
        # standalone operator tokens so multi-command lines validate segment by segment
        lex = shlex.shlex(command_text, posix=True, punctuation_chars=True)
        lex.commenters = "#"
        lex.wordchars += "@{}$:"  # keep `--json @file.json`, `{owner}/{repo}`, `${VAR:-{x}}` intact
        return list(lex)
    except ValueError:
        return None


def strip_global_options(tokens: list[str], global_options: dict) -> list[str]:
    while tokens:
        head = tokens[0]
        if "=" in head and head.split("=", 1)[0] in global_options:
            tokens = tokens[1:]
            continue
        if head in global_options:
            tokens = tokens[1:]
            if global_options[head] == "value" and tokens and "=" not in tokens[0]:
                tokens = tokens[1:]
            continue
        if head.startswith("-"):
            # unknown pre-command flag (e.g. --version handled above); treat as drift later
            return tokens
        return tokens
    return tokens


def match_command_path(tokens: list[str], contract_commands: dict) -> tuple[list[str], list[str]]:
    """Longest-prefix match of token stream against contract command paths."""
    for stream in (tokens, tokens[1:] if tokens and tokens[0] == "grape" else None):
        if stream is None:
            continue
        for depth in range(min(len(stream), 5), 0, -1):
            candidate = " ".join(stream[:depth])
            if candidate in contract_commands:
                return stream[:depth], stream[depth:]
    return [], tokens


def validate_command(path: Path, line_no: int, source: str, command_text: str, contract: dict) -> list[Drift]:
    """Validate one doc command example. Handles multi-command lines (`a && b`, `a | jq`)
    by splitting at shell operators and validating each grape-leading segment."""
    tokens = tokenize(command_text)
    if tokens is None:
        return []
    segments: list[list[str]] = [[]]
    for idx, tok in enumerate(tokens):
        nxt = tokens[idx + 1] if idx + 1 < len(tokens) else ""
        if SHELL_OPERATOR_RE.match(tok):
            segments.append([])
        elif tok.isdigit() and nxt and SHELL_OPERATOR_RE.match(nxt):
            segments.append([])  # fd redirect prefix (`2` in `2>&1`, `2>/dev/null`)
        else:
            segments[-1].append(tok)
    drifts: list[Drift] = []
    for seg in segments:
        if not seg or seg[0] != "grape":
            continue  # pipeline continuation (`jq ...`, `echo ...`) is not a grape command
        drifts.extend(_validate_segment(path, line_no, source, command_text, seg, contract))
    return drifts


def _validate_segment(path: Path, line_no: int, source: str, command_text: str,
                      tokens: list[str], contract: dict) -> list[Drift]:
    drifts: list[Drift] = []
    tokens = tokens[1:]  # drop the leading `grape` executable token
    tokens = strip_global_options(tokens, contract["global_options"])
    if not tokens:
        return drifts

    passthrough = contract.get("builtin_passthrough", {})
    if tokens[0] in passthrough:
        if tokens[0] == "refresh" and len(tokens) > 1:
            drifts.append(Drift(path, line_no, "unexpected-arg",
                                f"`grape refresh` takes no arguments: {command_text}"))
        return drifts  # `commands <pattern>` / `git <anything>`: args unchecked by design

    cmd_path, rest = match_command_path(tokens, contract["commands"])
    if not cmd_path:
        group = tokens[0]
        if len(tokens) == 1:
            return drifts  # bare group mention (`grape tasks` in prose/tables) — not an invocation
        if any(t in ("-h", "--help") for t in rest):
            return drifts  # group-level `--help` invocation is always valid
        if source == "inline":
            return drifts  # prose/table mentions of unknown paths: too noisy to report
        drifts.append(Drift(path, line_no, "unknown-command",
                            f"`grape {group}` is not a contract command (see `grape commands`): {command_text}"))
        return drifts
    cmd_key = " ".join(cmd_path)
    spec = contract["commands"][cmd_key]
    options = spec.get("options", {})
    body_fields = {f["name"] for f in spec.get("body_fields", [])}
    # inline backtick mentions are prose shorthand: report only option/body-field level drift
    # (positional noise like `a2a handoff agent=sre` is documentation shorthand, not an invocation)
    prose_mode = source == "inline"

    # normalize bracketed optional syntax from signature tables: `[--ref]` -> `--ref`
    rest = [t[1:-1] if t.startswith("[") and t.endswith("]") else t for t in rest]
    # signature-style line (`grape issues get --owner --repo --number`, no values anywhere):
    # still check unknown options, but never missing-value / unexpected-arg (placeholders omitted by design)
    signature_mode = all(t.startswith("-") for t in rest)
    positional_reported = False  # report at most one missing-value/unexpected-arg per command

    i = 0
    while i < len(rest):
        tok = rest[i]
        if tok.startswith("-") and tok != "-":
            name, eq, inline_val = tok.partition("=")
            if name in options:
                takes_value = options[name]["value"]
                if takes_value and not eq:
                    value, consumed = consume_option_value(rest, i)
                    if consumed:
                        i += consumed
                        if name == "--json":
                            drifts.extend(check_json_body(path, line_no, value, body_fields))
                    elif not signature_mode and not prose_mode and not positional_reported:
                        positional_reported = True
                        drifts.append(Drift(path, line_no, "missing-value",
                                            f"option {name} requires a value: {command_text}"))
                elif not takes_value and eq:
                    drifts.append(Drift(path, line_no, "unexpected-value",
                                        f"option {name} does not take a value: {command_text}"))
            elif name in contract["global_options"]:
                if contract["global_options"][name] == "value" and not eq:
                    value, consumed = consume_option_value(rest, i)
                    i += consumed
            else:
                unknown = []
                for t in rest[i:]:
                    if SHELL_OPERATOR_RE.match(t):
                        break
                    if t.startswith("-") and t != "-":
                        n = t.partition("=")[0]
                        if n not in options and n not in contract["global_options"]:
                            unknown.append(n)
                drifts.append(Drift(path, line_no, "unknown-option",
                                    f"`{cmd_key}` does not support option(s) {', '.join(dict.fromkeys(unknown))} "
                                    f"(supported: {', '.join(sorted(k for k in options if k.startswith('--'))) or 'none'}): {command_text}"))
                return drifts
        elif not signature_mode and not prose_mode and not positional_reported:
            positional_reported = True
            drifts.append(Drift(path, line_no, "unexpected-arg",
                                f"unexpected positional argument `{tok}` after `grape {cmd_key}`: {command_text}"))
        i += 1
    return drifts


def consume_option_value(rest: list[str], i: int) -> tuple[str, int]:
    """Consume the value token(s) after a value-taking option at rest[i].

    Returns (value, consumed_token_count). Handles unquoted multi-token
    placeholders like `--number {真实 PR 编号}` and `--repo {owner}`.
    Returns ("", 0) when no value follows (next token is an option or boundary).
    """
    if i + 1 >= len(rest) or rest[i + 1].startswith("-") or SHELL_OPERATOR_RE.match(rest[i + 1]):
        return "", 0
    value = rest[i + 1]
    consumed = 1
    # unquoted multi-token placeholder: `{真实 PR 编号}` — consume until the closing brace
    if value.startswith("{") and not value.endswith("}"):
        while i + 1 + consumed < len(rest):
            nxt = rest[i + 1 + consumed]
            if nxt.startswith("--") or SHELL_OPERATOR_RE.match(nxt):
                break
            value += " " + nxt
            consumed += 1
            if nxt.endswith("}"):
                break
    return value, consumed


def check_json_body(path: Path, line_no: int, value: str, body_fields: set[str]) -> list[Drift]:
    """Coarse `--json` request-body check: unknown top-level keys only.

    Skips `@file.json` references and placeholder-laden payloads (no false positives).
    """
    if value.startswith("@") or not body_fields:
        return []
    try:
        payload = json.loads(value)
    except (json.JSONDecodeError, ValueError):
        return []  # shell-concatenated placeholders (`'"$VAR"'`) — unparseable by design
    if not isinstance(payload, dict):
        return []
    unknown = sorted(k for k in payload if k not in body_fields)
    if unknown:
        return [Drift(path, line_no, "unknown-body-field",
                      f"--json body has field(s) not in contract: {', '.join(unknown)}")]
    return []


# ---------------------------------------------------------------- driver

def scan(root: Path, contract: dict) -> list[Drift]:
    known_groups = {cmd.split()[0] for cmd in contract["commands"]}
    drifts: list[Drift] = []
    seen: set[tuple] = set()
    for md in iter_reference_files(root):
        for line_no, command_text, source in extract_candidates(md, known_groups):
            for d in validate_command(md, line_no, source, command_text, contract):
                key = (str(d.path), d.line, d.kind, d.message)
                if key not in seen:
                    seen.add(key)
                    drifts.append(d)
    return drifts


def main() -> int:
    ap = argparse.ArgumentParser(description="Check runbook grape command examples against CLI contract snapshot")
    ap.add_argument("--contract", default=str(DEFAULT_CONTRACT))
    ap.add_argument("--root", default=str(DEFAULT_SCAN_ROOT))
    ap.add_argument("--report-only", action="store_true", help="print drifts but exit 0 (report mode)")
    ap.add_argument("--regen", action="store_true", help="regenerate the contract snapshot before scanning")
    args = ap.parse_args()

    if args.regen:
        proc = subprocess.run([sys.executable, str(GEN_SCRIPT)], capture_output=True, text=True, timeout=300)
        if proc.returncode != 0:
            print(proc.stderr, file=sys.stderr)
            return 2

    contract = load_contract(Path(args.contract))
    drifts = scan(Path(args.root), contract)

    scanned = sum(1 for _ in iter_reference_files(Path(args.root)))
    print(f"scanned {scanned} files under {args.root} against contract {contract['cli_version']} "
          f"({len(contract['commands'])} commands)")
    if not drifts:
        print("OK: no grape CLI documentation drift detected")
        return 0
    print(f"DRIFT: {len(drifts)} issue(s) found (fix docs, or `grape refresh` + --regen if the contract evolved):")
    for d in drifts:
        print(f"  {d}")
    return 0 if args.report_only else 1


if __name__ == "__main__":
    sys.exit(main())
