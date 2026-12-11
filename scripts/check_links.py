#!/usr/bin/env python3
"""Check relative links in repository Markdown files.

Only local, relative link targets are checked. External URLs, mail links and
pure fragment links are ignored. Fenced code blocks are skipped so command
examples do not produce false positives.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from urllib.parse import unquote, urlparse

ROOT = Path(__file__).resolve().parent.parent
LINK_RE = re.compile(r"!?\[[^\]]*\]\(\s*(<[^>]+>|[^)\s]+)(?:\s+[\"'][^\"']*[\"'])?\s*\)")
FENCE_RE = re.compile(r"```.*?```", re.DOTALL)


def strip_code_fences(text: str) -> str:
    return FENCE_RE.sub("", text)


def is_external(target: str) -> bool:
    parsed = urlparse(target)
    return bool(parsed.scheme or target.startswith("//") or target.startswith("mailto:"))


def main() -> int:
    failures: list[str] = []
    markdown_files = sorted(
        p for p in ROOT.rglob("*.md") if ".git" not in p.parts
    )
    checked = 0

    for source in markdown_files:
        text = strip_code_fences(source.read_text(encoding="utf-8"))
        for match in LINK_RE.finditer(text):
            raw = match.group(1).strip()
            if raw.startswith("<") and raw.endswith(">"):
                raw = raw[1:-1]
            if not raw or raw.startswith("#") or is_external(raw):
                continue

            target_path = unquote(raw.split("#", 1)[0].split("?", 1)[0])
            if not target_path:
                continue

            checked += 1
            resolved = (source.parent / target_path).resolve()
            if not resolved.exists():
                rel_source = source.relative_to(ROOT)
                failures.append(f"{rel_source}: missing link target {raw!r}")

    if failures:
        print("FAILED", file=sys.stderr)
        for line in failures:
            print(line, file=sys.stderr)
        return 1

    print(f"PASS  {checked} relative link(s) across {len(markdown_files)} Markdown file(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
