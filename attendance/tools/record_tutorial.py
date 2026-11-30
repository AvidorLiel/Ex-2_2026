"""Record the ~2-minute tutorial video of the real app (lecturer on a laptop, student on a phone).

One command, from attendance/ (stop the normal server first - this script runs its own on :5000):
    pip install -r requirements-video.txt
    python tools/record_tutorial.py

What it does:
  1. backs up attendance.db (the demo database - invented names only) to tutorial_video/,
  2. starts the app on http://localhost:5000 (PUBLIC_BASE_URL=http://localhost:5000, so no tunnel address
     appears; secret keys and the lecturer code are never shown - key fields are hidden in the recording),
  3. records each screen with Playwright in the installed Microsoft Edge (1280x720 lecturer,
     390x844 student), with a short Hebrew caption and a circle on every click,
  4. joins the clips with ffmpeg (imageio-ffmpeg) into tutorial_video/tutorial.mp4,
  5. stops the server and RESTORES attendance.db from the backup.
Slow AI calls (lecture summary, homework review) run between clips, so the clips stay short.
The captions are in docs/tutorial-script.md.
"""
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ATT = Path(__file__).resolve().parents[1]
OUT = ATT / "tutorial_video"
BASE = "http://localhost:5000"
PW = "demo1234"
LECTURER = "lecturer@demo.local"
STUDENT = "student11@demo.local"          # not linked yet in the demo data: shows joining + picking the name
LAPTOP = {"width": 1280, "height": 720}
PHONE = {"width": 390, "height": 844}

# Hide anything secret while recording (course key / key link) and add the caption + click styles.
INIT = """
(() => {
  const css = `#courseInfo, #courseLinkBox, #localWarn { display: none !important; }
  #tutCap { position: fixed; left: 0; right: 0; bottom: 0; z-index: 99999; background: #0B2A5B; color: #fff;
            font: 700 28px Assistant, Segoe UI, Arial, sans-serif; text-align: center; padding: 14px 10px;
            direction: rtl; box-shadow: 0 -4px 16px rgba(0,0,0,.25); }
  .tutRing { position: fixed; z-index: 99998; width: 54px; height: 54px; margin: -27px 0 0 -27px;
             border: 5px solid #E0A31A; border-radius: 50%; pointer-events: none; animation: tutPulse .9s ease-out; }
  @keyframes tutPulse { from { transform: scale(.4); opacity: 1; } to { transform: scale(1.2); opacity: .2; } }`;
  const add = () => { const s = document.createElement("style"); s.textContent = css; document.head.appendChild(s); };
  if (document.head) add(); else document.addEventListener("DOMContentLoaded", add);
})();
"""
TRANSCRIPT = """WEBVTT

00:00:01.000 --> 00:00:20.000
המרצה: היום נדבר על בדיקות יחידה ועל פיתוח מונחה בדיקות, TDD.

00:00:20.000 --> 00:00:45.000
המרצה: קודם כותבים בדיקה שנכשלת, אחר כך את הקוד המינימלי שמעביר אותה, ואז משפרים.

00:00:45.000 --> 00:01:10.000
סטודנט: מתי כדאי להשתמש באובייקט מדומה ולא באובייקט אמיתי?

00:01:10.000 --> 00:01:40.000
המרצה: כשהתלות איטית או חיצונית, למשל שירות רשת. לשבוע הבא: לכתוב שלוש בדיקות לפונקציה חדשה.
"""


def http(method, path, body=None, headers=None, cookie=None):
    req = urllib.request.Request(BASE + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json", **(headers or {}),
                                          **({"Cookie": cookie} if cookie else {})})
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.loads(r.read().decode("utf-8")), r.headers


def login_cookie(email):
    _, h = http("POST", "/api/auth/login", {"email": email, "password": PW})
    return h.get("Set-Cookie", "").split(";")[0]


def wait_server():
    for _ in range(60):
        try:
            urllib.request.urlopen(BASE + "/login", timeout=2)
            return
        except Exception:
            time.sleep(0.5)
    raise SystemExit("the server did not start")


class Recorder:
    def __init__(self, browser):
        self.browser, self.clips = browser, []

    def clip(self, size, email=None):
        n = len(self.clips) + 1
        ctx = self.browser.new_context(viewport=size, record_video_dir=str(OUT / "clips" / f"{n:02d}"),
                                       record_video_size=size, locale="he-IL")
        ctx.add_init_script(INIT)
        if email:
            ctx.request.post(BASE + "/api/auth/login", data={"email": email, "password": PW})
        page = ctx.new_page()
        self.clips.append((ctx, page, size))
        return page

    def close(self, page):
        ctx = next(c for c, p, s in self.clips if p is page)
        ctx.close()


def caption(page, text):
    page.evaluate("""t => { let c = document.getElementById('tutCap');
        if (!c) { c = document.createElement('div'); c.id = 'tutCap'; document.body.appendChild(c); }
        c.textContent = t; }""", text)


def tap(page, locator, pause=0.6):
    """Circle on the element, then click it."""
    el = page.locator(locator).first
    el.scroll_into_view_if_needed()
    box = el.bounding_box()
    if box:
        page.evaluate("""([x, y]) => { const r = document.createElement('div'); r.className = 'tutRing';
            r.style.left = x + 'px'; r.style.top = y + 'px'; document.body.appendChild(r);
            setTimeout(() => r.remove(), 1400); }""", [box["x"] + box["width"] / 2, box["y"] + box["height"] / 2])
    time.sleep(pause)
    el.click()


def ring(page, locator):
    """Circle only (no click) - to point at something."""
    el = page.locator(locator).first
    el.scroll_into_view_if_needed()
    box = el.bounding_box()
    if box:
        page.evaluate("""([x, y, w, h]) => { const r = document.createElement('div'); r.className = 'tutRing';
            r.style.left = x + 'px'; r.style.top = y + 'px'; r.style.width = Math.max(54, w + 20) + 'px';
            r.style.height = Math.max(54, h + 20) + 'px'; r.style.margin = (-(Math.max(54, h + 20)) / 2) + 'px 0 0 ' +
            (-(Math.max(54, w + 20)) / 2) + 'px'; r.style.borderRadius = '18px'; r.style.animation = 'none';
            document.body.appendChild(r); setTimeout(() => r.remove(), 3500); }""",
                      [box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, box["width"], box["height"]])


def record():
    from playwright.sync_api import sync_playwright
    lec_cookie = login_cookie(LECTURER)
    course = next(c for c in http("GET", "/api/my/courses", cookie=lec_cookie)[0]["courses"]
                  if "דמו" in c["name"] and "מבוא" in c["name"])
    cid, code = course["id"], course["join_code"]
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge")
        R = Recorder(browser)

        # 1. opening
        pg = R.clip(LAPTOP)
        pg.set_content("""<html dir="rtl"><body style="margin:0;height:100vh;display:flex;align-items:center;
            justify-content:center;background:#1C6FC2;font-family:Assistant,Segoe UI,Arial;color:#fff">
            <div style="text-align:center"><div style="font-size:72px;font-weight:700">נוכחות חכמה</div>
            <div style="font-size:30px;margin-top:12px">מדריך קצר: מרצה וסטודנט</div></div></body></html>""")
        pg.add_style_tag(content="#tutCap{position:fixed;left:0;right:0;bottom:0;background:#0B2A5B;color:#fff;"
                                 "font:700 28px Assistant,Segoe UI,Arial;text-align:center;padding:14px}")
        caption(pg, "נוכחות חכמה – מרצה וסטודנט")
        time.sleep(5)
        R.close(pg)

        # 2. lecturer: my courses + the join code
        pg = R.clip(LAPTOP, LECTURER)
        pg.goto(BASE + "/lecturer#tab=course")
        pg.wait_for_selector("#joinCode:not(:empty)")
        caption(pg, "מרצה: הקורסים שלי וקוד ההצטרפות")
        time.sleep(1.5)
        ring(pg, "#joinCode")
        time.sleep(1.5)
        tap(pg, "#joinCopy")
        time.sleep(3)
        R.close(pg)

        # 3. student (phone): log in, join with the code, pick the name
        pg = R.clip(PHONE)
        pg.goto(BASE + "/login")
        caption(pg, "סטודנט: התחברות")
        pg.fill("#email", STUDENT)
        pg.fill("#password", PW)
        tap(pg, "#loginBtn")
        pg.wait_for_selector("#code")
        caption(pg, "הצטרפות לקורס עם הקוד מהמרצה")
        pg.fill("#code", code)
        tap(pg, "#joinBtn")
        pg.wait_for_selector(".pick")
        caption(pg, "בוחרים את השם מרשימת הקורס")
        time.sleep(1.2)
        tap(pg, ".pick")
        time.sleep(2.5)
        R.close(pg)

        # 4. lecturer: new lecture + projector with the attendance QR
        pg = R.clip(LAPTOP, LECTURER)
        pg.goto(BASE + "/lecturer#tab=lecture")
        caption(pg, "מרצה: פותחים הרצאה חדשה")
        pg.wait_for_selector("#openBtn")
        if pg.locator("#live:not(.hidden)").count():          # an old open lecture in this browser -> new one
            tap(pg, "#newBtnTop")
            pg.wait_for_selector("#openBtn")
        pg.fill("#course", "הרצאה 4 – בדיקות יחידה")
        tap(pg, "#openBtn")
        pg.wait_for_selector("#live:not(.hidden)")
        lec = pg.evaluate("JSON.parse(localStorage.getItem('att_lecture'))")
        time.sleep(1.5)
        ring(pg, "#projLink")
        time.sleep(1.5)
        pg.goto(f"{BASE}/projector#sid={lec['sid']}&key={lec['key']}")
        caption(pg, "מסך המקרן: QR נוכחות שמתחלף כל 10 שניות")
        time.sleep(5)
        R.close(pg)
        sid, ah = lec["sid"], {"X-Admin-Key": lec["key"]}

        # (between clips) 9 more demo students check in, so the counters look like a class
        for i in range(1, 10):
            ck = login_cookie(f"student{i:02d}@demo.local")
            qr = http("GET", f"/api/sessions/{sid}/qr", headers=ah)[0]["payload"]
            http("POST", "/api/attend", {"qr": qr, "device_id": f"tutorial-device-{i}"}, cookie=ck)
        http("POST", f"/api/polls/{sid}", {"question": "מה הכי ברור היום?", "options": ["בדיקות יחידה", "TDD", "מוקים"]},
             headers=ah)

        # 5. student: check in (the real flow with a valid token; in class the camera reads it)
        pg = R.clip(PHONE, STUDENT)
        pg.goto(BASE + f"/scan?s={sid}")
        caption(pg, "בפועל סורקים את הקוד במצלמה")
        pg.wait_for_selector("#accountCard:not(.hidden)")
        time.sleep(1.5)
        ring(pg, "#scanBtn")
        time.sleep(1.2)
        qr = http("GET", f"/api/sessions/{sid}/qr", headers=ah)[0]["payload"]
        pg.evaluate("t => onScan(t)", qr)                     # the same function the camera calls
        pg.wait_for_selector("#msg.ok")
        device = pg.evaluate("localStorage.getItem('att_device_id')")   # the same "phone" in the next clips
        caption(pg, "נרשמת לנוכחות ✔")
        time.sleep(3)
        R.close(pg)

        # 6. lecturer: headcount + trust check
        pg = R.clip(LAPTOP, LECTURER)
        pg.goto(BASE + "/lecturer#tab=lecture")
        pg.evaluate("s => localStorage.setItem('att_lecture', JSON.stringify(s))", lec)
        pg.reload()
        pg.wait_for_selector("#live:not(.hidden)")
        caption(pg, "ספירת אנשים מתמונה, או הזנה ידנית")
        pg.locator("#photo").scroll_into_view_if_needed()
        ring(pg, "#countBtn")
        time.sleep(1.5)
        pg.fill("#manual", "10")
        tap(pg, "#manualBtn")
        pg.wait_for_selector("#trust.GREEN")
        caption(pg, "בדיקת אמינות: ירוק, צהוב או אדום")
        ring(pg, "#trust")
        time.sleep(3.5)
        R.close(pg)

        # 7a. student: question + poll
        pg = R.clip(PHONE, STUDENT)
        pg.goto(BASE + f"/scan?s={sid}")
        pg.wait_for_selector("#accountCard:not(.hidden)")
        pg.evaluate("d => localStorage.setItem('att_device_id', d)", device)   # same phone as the check-in
        # a new browser context has no saved check-in: scan again (already registered = ok) -> the cards appear
        pg.evaluate("t => onScan(t)", http("GET", f"/api/sessions/{sid}/qr", headers=ah)[0]["payload"])
        pg.wait_for_selector("#commentsCard textarea")
        caption(pg, "סטודנט: שולח שאלה ועונה לסקר")
        pg.locator("#commentsCard textarea").fill("אפשר עוד דוגמה ל-TDD?")
        tap(pg, "#commentsCard button:has-text('שליחה')")
        time.sleep(1)
        pg.wait_for_selector("#pollsScan button")
        tap(pg, "#pollsScan button:has-text('TDD')")
        time.sleep(2.5)
        R.close(pg)

        # 7b. lecturer sees both
        pg = R.clip(LAPTOP, LECTURER)
        pg.goto(BASE + "/lecturer#tab=lecture")
        pg.evaluate("s => localStorage.setItem('att_lecture', JSON.stringify(s))", lec)
        pg.reload()
        pg.wait_for_selector("#commentsList .cm-item")
        caption(pg, "המרצה רואה את השאלות ואת תוצאות הסקר")
        pg.locator("#commentsCard").scroll_into_view_if_needed()
        ring(pg, "#commentsList .cm-item")
        time.sleep(2.5)
        pg.locator("#pollsCard").scroll_into_view_if_needed()
        ring(pg, "#pollsCard")
        time.sleep(3)
        R.close(pg)

        # (between clips) the AI lecture summary from a recording / transcript - real Gemini call
        tmp = OUT / "lecture.vtt"
        tmp.write_text(TRANSCRIPT, encoding="utf-8")
        boundary = "----tutorial"
        body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"lecture.vtt\"\r\n"
                f"Content-Type: text/vtt\r\n\r\n").encode() + tmp.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
        req = urllib.request.Request(f"{BASE}/api/summary/{sid}", data=body, method="POST",
                                     headers={**ah, "Content-Type": f"multipart/form-data; boundary={boundary}"})
        urllib.request.urlopen(req, timeout=300).read()

        # 8. lecturer: lecture summary (AI)
        pg = R.clip(LAPTOP, LECTURER)
        pg.goto(BASE + "/lecturer#tab=lecture")
        pg.evaluate("s => localStorage.setItem('att_lecture', JSON.stringify(s))", lec)
        pg.reload()
        pg.wait_for_selector("#summaryCard h3")
        caption(pg, "סיכום הרצאה מהקלטה או תמליל (AI)")
        pg.locator("#summaryCard h3").first.scroll_into_view_if_needed()
        time.sleep(2)
        pg.mouse.wheel(0, 260)
        time.sleep(4)
        R.close(pg)

        # 9a. student submits the assignment
        a = next(x for x in http("GET", f"/api/courses/{cid}/assignments", cookie=lec_cookie)[0]["assignments"])
        pg = R.clip(PHONE, STUDENT)
        pg.goto(f"{BASE}/homework/{a['id']}")
        pg.wait_for_selector("#textBox:not(.hidden)")
        caption(pg, "מטלה: הסטודנט מגיש מהטלפון")
        pg.fill("#answer", "מחלקה Course מכילה רשימת Lecture; לכל Lecture יש Registration. "
                           "הקשר הוא הרכבה, כי הרצאה לא קיימת בלי קורס.")
        tap(pg, "#submitBtn")
        pg.wait_for_selector("#msg.ok")
        time.sleep(2.5)
        R.close(pg)

        # (between clips) the AI review - real Gemini call
        http("POST", f"/api/courses/{cid}/assignments/{a['id']}/review", cookie=lec_cookie)

        # 9b. lecturer: review with the suggested score
        pg = R.clip(LAPTOP, LECTURER)
        pg.goto(BASE + "/lecturer#tab=homework")
        pg.wait_for_selector("#homeworkCard button:has-text('הצג הגשות')")
        caption(pg, "המרצה מריץ בדיקת AI ורואה ציון מוצע")
        tap(pg, "#homeworkCard button:has-text('הצג הגשות')")
        pg.wait_for_selector("#homeworkCard table.hw")
        tap(pg, "#homeworkCard button:has-text('הצג ביקורת')")
        time.sleep(0.8)
        ring(pg, "#homeworkCard tr.full:not(.hidden) p")
        time.sleep(3.5)
        R.close(pg)

        # 9c. student: feedback only (no score)
        pg = R.clip(PHONE, STUDENT)
        pg.goto(f"{BASE}/homework/{a['id']}")
        pg.wait_for_selector("#mineCard:not(.hidden)")
        caption(pg, "הסטודנט רואה משוב בלבד, בלי ציון")
        pg.locator("#mineCard").scroll_into_view_if_needed()
        time.sleep(5)
        R.close(pg)

        # 10. end: Excel report + "🏠 דף הבית"
        pg = R.clip(LAPTOP, LECTURER)
        pg.goto(BASE + "/lecturer#tab=lecture")
        pg.evaluate("s => localStorage.setItem('att_lecture', JSON.stringify(s))", lec)
        pg.reload()
        pg.wait_for_selector("#live:not(.hidden)")
        caption(pg, "דוח Excel, ו\"🏠 דף הבית\" תמיד למעלה")
        ring(pg, "#reportLink")
        time.sleep(2.5)
        ring(pg, "#appNav a[data-nav]")
        time.sleep(3.5)
        R.close(pg)
        browser.close()
    return sorted((OUT / "clips").glob("*/*.webm"))


def join_clips(clips):
    import imageio_ffmpeg
    ff = imageio_ffmpeg.get_ffmpeg_exe()
    args, filters = [ff, "-y"], []
    for i, c in enumerate(clips):
        args += ["-i", str(c)]
        # every clip -> 1280x720; the phone clips are centred on the dark-blue background
        filters.append(f"[{i}:v]scale=1280:720:force_original_aspect_ratio=decrease,"
                       f"pad=1280:720:(ow-iw)/2:(oh-ih)/2:color=0x0B2A5B,setsar=1,fps=25[v{i}]")
    filters.append("".join(f"[v{i}]" for i in range(len(clips))) + f"concat=n={len(clips)}:v=1:a=0[out]")
    out = OUT / "tutorial.mp4"
    subprocess.run(args + ["-filter_complex", ";".join(filters), "-map", "[out]", "-c:v", "libx264",
                           "-pix_fmt", "yuv420p", "-crf", "23", str(out)], check=True, capture_output=True)
    return out


def prepare(db):
    """So the video can show joining: the recording student is not in the demo course yet
    (the database is restored from the backup afterwards)."""
    import sqlite3
    con = sqlite3.connect(db)
    uid = con.execute("SELECT id FROM users WHERE email=?", (STUDENT,)).fetchone()
    if not uid:
        raise SystemExit("demo accounts missing - run: python tools/reset_demo.py")
    con.execute("DELETE FROM course_members WHERE user_id=?", uid)
    con.execute("DELETE FROM course_pending WHERE user_id=?", uid)
    con.execute("UPDATE course_roster SET user_id='' WHERE user_id=?", uid)
    con.commit()
    con.close()


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        urllib.request.urlopen(BASE + "/login", timeout=2)
        raise SystemExit("A server already runs on :5000 - stop it first (this script starts its own).")
    except OSError:
        pass
    if (OUT / "clips").exists():
        shutil.rmtree(OUT / "clips")
    OUT.mkdir(parents=True, exist_ok=True)
    db = ATT / "attendance.db"
    backup = OUT / "attendance.before-recording.db"
    shutil.copy2(db, backup)                               # the demo database is restored at the end
    prepare(db)                                            # only in this copy-protected run (restored below)
    env = {**os.environ, "PUBLIC_BASE_URL": "http://localhost:5000"}   # never the tunnel address in the video
    server = subprocess.Popen([sys.executable, "app.py"], cwd=ATT, env=env,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        wait_server()
        clips = record()
    finally:
        server.terminate()
        server.wait(timeout=20)
        time.sleep(1)
        shutil.copy2(backup, db)                           # restore the demo database
        print("demo database restored")
    out = join_clips(clips)
    import imageio_ffmpeg
    n, secs = imageio_ffmpeg.count_frames_and_secs(str(out))
    print(f"video: {out}  ({secs:.0f} s, {len(clips)} clips)")


if __name__ == "__main__":
    main()
