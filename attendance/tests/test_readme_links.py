"""README link tests.

The root README.md is the entry point for the grader. These tests make sure that
every relative Markdown link in it points to a file or folder that really exists
in the repository, and that the README links to every document in ``docs/``.

A missing README makes the tests FAIL (never skip).
"""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
README = ROOT / "README.md"
DOCS = ROOT / "docs"

# [text](target) - target stops at whitespace or ")"; an optional "title" is ignored.
LINK_RE = re.compile(r"\[[^\]]*\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")
EXTERNAL_PREFIXES = ("http://", "https://", "mailto:")


def _readme_text() -> str:
    try:
        return README.read_text(encoding="utf-8")
    except OSError:
        return ""


def _relative_targets(text: str) -> list:
    targets = []
    for raw in LINK_RE.findall(text):
        if raw.lower().startswith(EXTERNAL_PREFIXES):
            continue
        target = raw.split("#", 1)[0]
        if not target:  # pure in-page anchor like (#scope)
            continue
        if target not in targets:
            targets.append(target)
    return targets


def _normalise(target: str) -> str:
    return target[2:] if target.startswith("./") else target.rstrip("/")


README_TARGETS = _relative_targets(_readme_text())
DOC_FILES = sorted(p.name for p in DOCS.glob("*.md"))


def test_readme_exists():
    assert README.is_file(), "Root README.md is missing"


def test_readme_has_relative_links():
    assert README_TARGETS, "README.md has no relative links (docs index missing?)"


@pytest.mark.parametrize("target", README_TARGETS or ["<no relative links found>"])
def test_readme_relative_link_target_exists(target):
    assert README_TARGETS, "README.md has no relative links"
    path = ROOT / target
    assert path.exists(), f"README.md links to '{target}', which does not exist in the repo"


@pytest.mark.parametrize("doc_name", DOC_FILES or ["<no docs found>"])
def test_readme_links_to_every_doc(doc_name):
    assert DOC_FILES, "No docs/*.md files found"
    linked = {_normalise(t) for t in README_TARGETS}
    assert f"docs/{doc_name}" in linked, f"README.md does not link to docs/{doc_name}"
