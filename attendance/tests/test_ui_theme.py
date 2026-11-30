"""feature/ui-theme: A) one theme (theme.css) on every page, offline font fallback, visible
focus, touch targets, text contrast >= 4.5:1; B) lecturer navigation (course selector + 3 tabs,
old URLs), hints, questions card, field errors; C) assignments: blocked duplicate titles,
rubric default, readable date, submissions inside their card, PDF messages; D) compact course summary."""
import io
import re

import pytest

from app import BASE, create_app
from core.homework import (DEFAULT_CRITERIA, HomeworkError, HomeworkRepository, duplicate_title_message,
                           normalize_title, validate_pdf)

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


# ---------------- B. navigation ----------------
def test_lecturer_has_header_course_selector_and_three_tabs(client):
    html = client.get("/lecturer").get_data(as_text=True)
    assert "נוכחות חכמה" in html and 'class="app-header"' in html
    assert 'id="courseSelect"' in html and "➕ קורס חדש" in html and "קורס:" in html
    for tab, label in (("lecture", "🎓 הרצאה"), ("homework", "📝 מטלות"), ("course", "📊 הקורס")):
        assert f'data-tab="{tab}"' in html and label in html and f'id="tab-{tab}"' in html
    assert 'role="tablist"' in html and 'aria-selected' in html


def test_old_urls_still_work(client):
    for url in ("/lecturer", "/course", "/projector", "/scan", "/sheet"):
        assert client.get(url).status_code == 200, url
    course = client.get("/course").get_data(as_text=True)
    assert 'data-tab="course"' in course and "סיכום קורס" in course          # same hub, course tab
    html = _read("lecturer.html")
    assert 'h.get("cid")' in html and 'location.pathname === "/course"' in html   # old /course#cid=..&key=..


def test_welcome_steps_and_empty_states():
    html = _read("lecturer.html")
    assert "1. צרו קורס ← 2. פתחו הרצאה ← 3. הקרינו את ה-QR לכיתה" in html
    assert "עדיין אין הרצאות בקורס" in html
    assert "שם ההרצאה" in html and "שם הקורס / ההרצאה" not in html


def test_hints_are_text_not_buttons():
    html = _read("lecturer.html")
    m = re.search(r'<p id="startMsg" class="([^"]+)"', html)
    assert m and "hint" in m.group(1) and "msg" not in m.group(1)
    css = _read("theme.css")
    hint = re.search(r"\.hint\s*\{[^}]*\}", css).group(0)
    assert "background" not in hint and "border:" not in hint


def test_questions_card_separates_projector_switch_and_my_filter():
    js = _read("plugins/comments.lecturer.js")
    for s in ("🖥️ מה הכיתה רואה", "הצג שאלות על המקרן", 'role", "switch"',
              "הכיתה תראה את השאלות שלא נענו. שמות של שאלות אנונימיות מוסתרים.", "מוצג עכשיו לכיתה",
              "👁️ התצוגה שלי", "לא נענו", "נענו", "הכול", "נענה"):
        assert s in js, s
    assert 'type = "checkbox"' not in js


def test_field_errors_are_shown_under_the_field():
    js = _read("plugins.js")
    assert "ATT_FIELD_ERROR" in js and "field-error" in js and '"input"' in js
    for f in ("lecturer.html", "plugins/polls.lecturer.js"):
        assert "ATT_FIELD_ERROR(" in _read(f), f


# ---------------- D. course summary (compact table) ----------------
def test_course_summary_has_compact_student_rows(client):
    cid, h = _course(client)
    _import_roster(client, cid, h["X-Course-Key"], ROSTER)
    sids = []
    for i in range(6):
        d = client.post(f"/api/courses/{cid}/sessions", headers=h, json={"title": f"הרצאה {i}"}).get_json()
        sids.append((d["session_id"], {"X-Admin-Key": d["admin_key"]}))
    for sid, ah in sids[:4]:
        qr = client.get(f"/api/sessions/{sid}/qr", headers=ah).get_json()["payload"]
        client.post("/api/attend", json={"qr": qr, "student_name": ROSTER[0], "device_id": "d1"})
    d = client.get(f"/api/courses/{cid}", headers=h).get_json()
    st = {s["name"]: s for s in d["summary"]["students"]}
    assert st[ROSTER[0]]["present"] == 4 and st[ROSTER[0]]["total"] == 6 and st[ROSTER[0]]["percent"] == 67
    assert st[ROSTER[1]]["percent"] == 0
    last = st[ROSTER[0]]["last5"]
    assert len(last) == 5 and [x["present"] for x in last] == [True, True, True, False, False]
    assert {"date", "title"} <= set(last[0])
    assert len(d["summary"]["headers"]) == 1 + 6 + 2                            # Excel matrix unchanged


def test_course_summary_colours_and_dots():
    html = _read("lecturer.html")
    for s in ("5 הרצאות אחרונות", "מתוך", "dot", "pct-good", "pct-mid", "pct-bad"):
        assert s in html, s


# ---------------- C. assignments ----------------
def test_title_messages_name_the_problem(tmp_path):
    repo = HomeworkRepository(str(tmp_path / "h.db"))
    with pytest.raises(HomeworkError) as e:
        repo.create_assignment("c", "  ", "", "2027-01-05T10:00")
    assert e.value.message == "חסרה כותרת" and e.value.field == "title"
    with pytest.raises(HomeworkError) as e:
        repo.create_assignment("c", "א" * 135, "", "2027-01-05T10:00")
    assert e.value.message == "הכותרת ארוכה מדי (135/120 תווים)"


def test_duplicate_title_is_blocked_in_the_same_course_only(client):
    cid, h = _course(client)
    cid2, h2 = _course(client, "אחר")
    assert _create(client, cid, h, "תרגיל 1").status_code == 200
    r = _create(client, cid, h, "  תרגיל   1 ")
    assert r.status_code == 409 and r.get_json()["code"] == "duplicate_title"
    assert r.get_json()["error"] == "כבר יש מטלה בשם 'תרגיל 1' בקורס הזה. תנו לה שם אחר, למשל 'תרגיל 1 – מועד ב'."
    assert r.get_json()["field"] == "title"
    assert _create(client, cid2, h2, "תרגיל 1").status_code == 200                # another course: allowed


def test_closed_keeps_title_deleted_frees_it(client):
    cid, h = _course(client)
    aid = _create(client, cid, h, "תרגיל 2").get_json()["assignment_id"]
    client.post(f"/api/courses/{cid}/assignments/{aid}/close", headers=h, json={"closed": True})
    assert _create(client, cid, h, "תרגיל 2").status_code == 409
    client.delete(f"/api/courses/{cid}/assignments/{aid}", headers=h)
    assert _create(client, cid, h, "תרגיל 2").status_code == 200


def test_normalize_title_and_message():
    assert normalize_title("  a   b ") == "a b"
    assert duplicate_title_message("x") == "כבר יש מטלה בשם 'x' בקורס הזה. תנו לה שם אחר, למשל 'x – מועד ב'."


def test_default_criteria_used_when_empty():
    assert DEFAULT_CRITERIA == "נכונות, שלמות, בהירות, הצעות לשיפור"
    js = _read("plugins/homework.course.js")
    assert "קריטריונים לבדיקה (רובריקה) – לא חובה" in js and "DEFAULT_CRITERIA" in js


def test_assignment_form_ui_texts():
    js = _read("plugins/homework.course.js")
    for s in ("➕ מטלה חדשה", "הסתר הגשות", "הצג הגשות", "ההגשה עוד לא נבדקה. לחצו '🔍 בדוק הגשות' כדי לבדוק.",
              "hebrewDate", "weekday", "is-open"):
        assert s in js, s


# ---------------- 14. PDF messages (server) ----------------
@pytest.mark.parametrize("data,name,expected", [
    (b"", "", "יש לבחור קובץ PDF להגשה."),
    (b"\x89PNG\r\n\x1a\nxxxx", "photo.png", "הקובץ 'photo.png' הוא תמונה. במטלה הזו אפשר להגיש רק קובץ PDF."),
    (b"\xff\xd8\xff\xe0xxxx", "IMG_1.jpg", "הקובץ 'IMG_1.jpg' הוא תמונה. במטלה הזו אפשר להגיש רק קובץ PDF."),
    (b"PK\x03\x04xxxx", "hw.docx", "הקובץ 'hw.docx' הוא מסמך Word. שמרו אותו כ-PDF והעלו שוב."),
    (b"\xd0\xcf\x11\xe0xxxx", "hw.doc", "הקובץ 'hw.doc' הוא מסמך Word. שמרו אותו כ-PDF והעלו שוב."),
    (b"hello", "notes.txt", "סוג הקובץ '.txt' לא נתמך. אפשר להגיש רק PDF."),
    (b"%PDF-1.4 broken", "a.pdf", "לא הצלחנו לפתוח את הקובץ. נסו לשמור אותו מחדש כ-PDF ולהעלות שוב."),
])
def test_validate_pdf_messages(data, name, expected):
    with pytest.raises(HomeworkError) as e:
        validate_pdf(data, name)
    assert e.value.message == expected


def test_validate_pdf_too_big_and_ok():
    with pytest.raises(HomeworkError) as e:
        validate_pdf(PDF + b"0" * (12 * 1024 * 1024), "big.pdf")
    assert e.value.message == "הקובץ גדול מדי (12.0MB). הגודל המרבי הוא 10MB."
    validate_pdf(PDF, "ok.pdf")


def test_upload_image_is_rejected_with_its_name(client):
    cid, h = _course(client)
    aid = _create(client, cid, h, kind="pdf").get_json()["assignment_id"]
    r = client.post(f"/api/homework/{aid}/submit", data={"name": "דנה כהן", "device_id": "d1",
                    "file": (io.BytesIO(b"\x89PNG\r\n\x1a\nxx"), "photo.png")}, content_type="multipart/form-data")
    assert r.status_code == 400 and "'photo.png' הוא תמונה" in r.get_json()["error"]


def test_student_page_validates_pdf_before_submit():
    html = _read("homework.html")
    assert 'accept=".pdf,application/pdf"' in html
    for s in ("הוא תמונה. במטלה הזו אפשר להגיש רק קובץ PDF.", "💡 בטלפון: פתחו את התמונה ← הדפסה ← שמירה כ-PDF.",
              "הוא מסמך Word. שמרו אותו כ-PDF והעלו שוב.", "💡 ב-Word: קובץ ← שמירה בשם ← PDF.",
              "לא נתמך. אפשר להגיש רק PDF.", "הגודל המרבי הוא 10MB.",
              "לא הצלחנו לפתוח את הקובץ. נסו לשמור אותו מחדש כ-PDF ולהעלות שוב.", "יש לבחור קובץ PDF להגשה.",
              "❌", "pdfOk"):
        assert s in html, s


def test_assignment_empty_state_text():
    assert "עדיין אין מטלות בקורס. לחצו '➕ מטלה חדשה' כדי ליצור את הראשונה." in _read("plugins/homework.course.js")
    assert "ATT_FIELD_ERROR(" in _read("plugins/homework.course.js")


# ---------------- D. tables: search, chips, sort, no horizontal scroll ----------------
@pytest.mark.parametrize("src", ["lecturer.html", "sheet.html"])
def test_long_tables_have_search_chips_sort_and_phone_cards(src):
    html = _read(src)
    for s in ("type=\"search\"", "כולם", "נוכחים", "נעדרים", "data-sort"):
        assert s in html, (src, s)
    assert "מתחת ל-80% נוכחות" in _read("lecturer.html")
    css = _read("theme.css")
    assert "table.data" in css and "position: sticky" in css and "@media (max-width: 700px)" in css
    assert "white-space: nowrap" not in re.search(r"table\.data td[^{]*\{[^}]*\}", css).group(0)


def test_no_page_forces_horizontal_scroll():
    css = _read("theme.css") + _read("style.css")
    assert "overflow-x: auto" not in css and "white-space: nowrap" not in css
    for page in PAGES:
        assert "white-space:nowrap" not in _read(page).replace(" ", "")


def _import_roster(client, cid, key, names):
    """Items 7-8: a course uses ITS OWN roster (CSV import), no longer the global file."""
    import io as _io
    csv = ("name\n" + "\n".join(names) + "\n").encode("utf-8")
    r = client.post(f"/api/courses/{cid}/roster", headers={"X-Course-Key": key},
                    data={"file": (_io.BytesIO(csv), "r.csv")}, content_type="multipart/form-data")
    assert r.get_json()["ok"]
