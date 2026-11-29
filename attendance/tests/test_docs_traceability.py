"""Docs traceability tests.

These tests keep the design documents consistent with each other and with the
code: every functional requirement (FR) in the SRS is covered by the testing
strategy, every use case points to real FRs, every class in ``attendance/core``
appears in the diagrams, the diagrams contain the required Mermaid blocks, and
every deliverable marked "Done" in the SoW really exists.

A missing document makes the relevant test FAIL (never skip).
"""

import ast
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"
CORE = ROOT / "attendance" / "core"

SRS = DOCS / "SRS.md"
TESTING_STRATEGY = DOCS / "testing-strategy.md"
USE_CASES = DOCS / "use-cases.md"
DIAGRAMS = DOCS / "diagrams.md"
SOW = DOCS / "SoW.md"

FR_RE = re.compile(r"(?<![A-Za-z])FR-\d+")
UC_HEADING_RE = re.compile(r"^#{2,4}\s+(UC-\d+)\b", re.MULTILINE)
MERMAID_RE = re.compile(r"^```mermaid[ \t]*\n(.*?)^```", re.MULTILINE | re.DOTALL)
SOW_HEADER_RE = re.compile(
    r"^\|\s*#\s*\|\s*To Do item\s*\|\s*Delivered by\s*\|\s*Status\s*\|\s*$"
)
DOC_PATH_RE = re.compile(r"`(docs/[\w.-]+\.md)")


def _read(path: Path) -> str:
    """Read a doc, failing (not skipping) with a clear message if it is missing."""
    if not path.is_file():
        pytest.fail(f"Required document is missing: {path.relative_to(ROOT)}")
    return path.read_text(encoding="utf-8")


def _fr_ids(text: str) -> list:
    return sorted(set(FR_RE.findall(text)), key=lambda s: int(s.split("-")[1]))


def _srs_fr_ids_at_import() -> list:
    try:
        return _fr_ids(SRS.read_text(encoding="utf-8"))
    except OSError:
        return []


SRS_FR_IDS = _srs_fr_ids_at_import()


def _core_class_names() -> list:
    names = []
    for py in sorted(CORE.glob("*.py")):
        tree = ast.parse(py.read_text(encoding="utf-8"), filename=str(py))
        names.extend(n.name for n in tree.body if isinstance(n, ast.ClassDef))
    return names


CORE_CLASSES = _core_class_names()


# 1 ---------------------------------------------------------------------------
def test_srs_has_fr_ids():
    assert SRS_FR_IDS, f"No FR ids found in {SRS.relative_to(ROOT)} (missing or empty?)"


@pytest.mark.parametrize("fr_id", SRS_FR_IDS or ["<no FR ids found>"])
def test_every_fr_in_srs_is_in_testing_strategy(fr_id):
    assert SRS_FR_IDS, f"No FR ids found in {SRS.relative_to(ROOT)}"
    text = _read(TESTING_STRATEGY)
    pattern = re.compile(r"(?<![A-Za-z])" + re.escape(fr_id) + r"(?!\d)")
    assert pattern.search(text), (
        f"{fr_id} from SRS.md is not mentioned in docs/testing-strategy.md"
    )


# 2 ---------------------------------------------------------------------------
def test_every_use_case_references_existing_fr():
    srs_ids = set(_fr_ids(_read(SRS)))
    text = _read(USE_CASES)
    headings = list(UC_HEADING_RE.finditer(text))
    assert headings, "docs/use-cases.md has no use-case headings like '## UC-1 ...'"

    problems = []
    for i, m in enumerate(headings):
        end = headings[i + 1].start() if i + 1 < len(headings) else len(text)
        section = text[m.start():end]
        found = set(FR_RE.findall(section))
        valid = found & srs_ids
        if not valid:
            problems.append(
                f"{m.group(1)}: no FR id that exists in SRS.md "
                f"(found: {sorted(found) or 'none'})"
            )
    assert not problems, "Use cases without a valid FR reference:\n" + "\n".join(problems)


# 3 ---------------------------------------------------------------------------
@pytest.mark.parametrize("class_name", CORE_CLASSES or ["<no core classes found>"])
def test_every_core_class_is_in_diagrams(class_name):
    assert CORE_CLASSES, f"No classes found in {CORE.relative_to(ROOT)}"
    text = _read(DIAGRAMS)
    assert re.search(r"\b" + re.escape(class_name) + r"\b", text), (
        f"Class {class_name} (attendance/core) is not mentioned in docs/diagrams.md"
    )


# 4 ---------------------------------------------------------------------------
def test_diagrams_have_required_mermaid_blocks():
    text = _read(DIAGRAMS)
    kinds = []
    for block in MERMAID_RE.findall(text):
        first = next((ln.strip() for ln in block.splitlines() if ln.strip()), "")
        kinds.append(first.split()[0] if first else "")
    n_class = sum(k == "classDiagram" for k in kinds)
    n_seq = sum(k == "sequenceDiagram" for k in kinds)
    assert n_class >= 1, f"docs/diagrams.md needs >=1 mermaid classDiagram (found {n_class})"
    assert n_seq >= 2, f"docs/diagrams.md needs >=2 mermaid sequenceDiagram (found {n_seq})"


# 5 ---------------------------------------------------------------------------
def test_sow_done_deliverables_exist():
    lines = _read(SOW).splitlines()
    start = next((i for i, ln in enumerate(lines) if SOW_HEADER_RE.match(ln.strip())), None)
    assert start is not None, (
        "SoW.md deliverables table header '| # | To Do item | Delivered by | Status |' not found"
    )

    done_rows = 0
    missing = []
    for ln in lines[start + 1:]:
        ln = ln.strip()
        if not ln.startswith("|"):
            break
        cells = [c.strip() for c in ln.strip("|").split("|")]
        if len(cells) < 4 or set(cells[0]) <= set("-: "):
            continue  # separator row or malformed
        delivered_by, status = cells[2], cells[3]
        if not status.lower().startswith("done"):
            continue
        done_rows += 1
        for rel in DOC_PATH_RE.findall(delivered_by):
            if not (ROOT / rel).is_file():
                missing.append(f"row {cells[0]}: {rel}")

    assert done_rows >= 1, "SoW.md deliverables table has no 'Done' rows"
    assert not missing, "SoW marks these as Done but files are missing:\n" + "\n".join(missing)
