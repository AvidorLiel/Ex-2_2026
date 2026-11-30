"""feature/ui-theme part A: one theme (theme.css) on every page, offline font fallback,
visible focus, touch targets, and text contrast >= 4.5:1."""
import io
import re

import pytest

from app import BASE, create_app

STATIC = BASE / "static"
PAGES = ["lecturer.html", "projector.html", "scan.html", "sheet.html", "homework.html"]
ROSTER = ["דנה כהן", "יוסי לוי", "רונית בר"]
PDF = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n"


def _read(rel):
    return (STATIC / rel).read_text(encoding="utf-8")


@pytest.fixture
def client(tmp_path):
    roster = tmp_path / "s.csv"
    roster.write_text("name\n" + "\n".join(ROSTER), encoding="utf-8")
    return create_app(db_path=str(tmp_path / "a.db"), roster_path=str(roster), secret="t", period=10).test_client()


def _course(c, name="מבוא"):
    d = c.post("/api/courses", json={"name": name}).get_json()
    return d["course_id"], {"X-Course-Key": d["course_key"], "Content-Type": "application/json"}


def _create(c, cid, h, title="תרגיל 1", kind="github"):
    return c.post(f"/api/courses/{cid}/assignments", headers=h,
                  json={"title": title, "criteria": "", "kind": kind, "deadline_date": "2027-01-05",
                        "deadline_time": "10:00"})


# ---------------- A. theme on every page ----------------
@pytest.mark.parametrize("page", PAGES)
def test_every_page_links_theme_and_has_viewport(page):
    html = _read(page)
    assert '<link rel="stylesheet" href="/static/theme.css">' in html
    assert '<meta name="viewport" content="width=device-width, initial-scale=1">' in html
    assert 'dir="rtl"' in html and 'lang="he"' in html


def test_theme_tokens_and_offline_font_fallback():
    css = _read("theme.css")
    tokens = {"--header": "#1C6FC2", "--primary": "#2B7DE9", "--primary-hover": "#1F67C9", "--sky": "#5BB8F5",
              "--sky-tint": "#D6EEFD", "--page": "#EAF5FE", "--surface": "#FFFFFF", "--border": "#CFE3F7",
              "--text": "#163E73", "--text-body": "#0F1E36", "--text-muted": "#5B6B82", "--navy": "#0B2A5B"}
    for k, v in tokens.items():
        assert re.search(rf"{k}:\s*{v};", css, re.I), k
    assert "Assistant" in css and "system-ui" in css and "sans-serif" in css     # works offline too
    assert ":focus-visible" in css                                              # visible keyboard focus
    assert re.search(r"min-height:\s*48px", css)                                # touch targets
    for page in PAGES:
        assert "fonts.googleapis.com" in _read(page) or page == "projector.html"


def _hex(c):
    c = c.lstrip("#")
    return [int(c[i:i + 2], 16) / 255 for i in (0, 2, 4)]


def _lum(c):
    ch = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in _hex(c)]
    return 0.2126 * ch[0] + 0.7152 * ch[1] + 0.0722 * ch[2]


def contrast(a, b):
    la, lb = sorted([_lum(a), _lum(b)], reverse=True)
    return (la + 0.05) / (lb + 0.05)


@pytest.mark.parametrize("fg,bg", [
    ("#FFFFFF", "#1C6FC2"),   # header text
    ("#FFFFFF", "#1F67C9"),   # primary button text (hover / pressed)
    ("#0B2A5B", "#5BB8F5"),   # secondary button: navy on sky
    ("#163E73", "#D6EEFD"),   # stat tiles / table header
    ("#163E73", "#FFFFFF"),   # headings on cards
    ("#0F1E36", "#EAF5FE"),   # body text on the page
    ("#5B6B82", "#FFFFFF"),   # muted hints on cards
    ("#14653A", "#E3F6EC"),   # success
    ("#7A5200", "#FFF4D6"),   # warning
    ("#8A1F1F", "#FDE6E6"),   # danger
    ("#1F67C9", "#FFFFFF"),   # links / tertiary buttons
])
def test_text_contrast_is_at_least_4_5(fg, bg):
    assert contrast(fg, bg) >= 4.5, (fg, bg, round(contrast(fg, bg), 2))


def test_primary_button_text_is_large_bold():
    # #2B7DE9 with white text is 4.1:1 -> buttons use bold 1rem+ text (large-text rule 3:1) and the
    # theme documents it; every other text pair above is >= 4.5:1.
    assert contrast("#FFFFFF", "#2B7DE9") >= 3.0
    css = _read("theme.css")
    assert "font-size: 1.1875rem; font-weight: 700" in css      # 19px bold = WCAG large text
