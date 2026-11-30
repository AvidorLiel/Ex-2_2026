"""chore/repo-clarity: the delivered app is clear from the README, and Sagi's prototype lives in
alternative-platform/ with docker-compose paths that still resolve (relative to that folder)."""
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
ALT = REPO / "alternative-platform"


def test_prototype_moved_together_and_root_is_clean():
    for name in ("backend", "frontend", "docker-compose.yml", "docker-compose.test.yml", ".dockerignore",
                 ".env.example", "IMPLEMENTATION_STATUS.md", "PROJECT_DECISIONS_ADDENDUM.md", "master_prompt.txt",
                 "README.md"):
        assert (ALT / name).exists(), name
        if name != "README.md":
            assert not (REPO / name).exists(), f"{name} still at the repo root"
    assert list(ALT.glob("GEMINI_*.md")) and not list(REPO.glob("GEMINI_*.md"))
    assert "Infrastructure prototype by Sagi Azuz" in (ALT / "README.md").read_text(encoding="utf-8")


def test_docker_compose_relative_paths_still_resolve():
    for f in ("docker-compose.yml", "docker-compose.test.yml"):
        text = (ALT / f).read_text(encoding="utf-8")
        paths = set(re.findall(r"(?:context:|source:|-)\s*(\./[\w./-]+)", text))
        assert paths, f
        for p in paths:
            local = p.split(":")[0]
            assert (ALT / local).exists(), f"{f}: {local}"


def test_readme_says_where_to_run():
    text = (REPO / "README.md").read_text(encoding="utf-8")
    head = text[:1500]
    assert "Run the project: the attendance/ folder" in head and "All 5 features live here." in head
    for cmd in ("cd attendance", r".venv\Scripts\activate", "python app.py"):
        assert cmd in head, cmd
    assert "actions/workflows/tests.yml/badge.svg" in head
    assert "## Screenshots" in text
    for shot in ("projector", "checkin", "lecturer", "excel", "assignments"):
        assert f"docs/screenshots/{shot}.png" in text and (REPO / "docs" / "screenshots" / f"{shot}.png").exists(), shot


def test_docs_do_not_point_to_old_root_paths():
    for p in [REPO / "README.md", REPO / "CLAUDE.md", *(REPO / "docs").glob("*.md")]:
        text = p.read_text(encoding="utf-8")
        assert not re.search(r"\]\((\./)?(backend|frontend)/", text), p.name
