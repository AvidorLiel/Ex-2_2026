# Tutorial video – script (≈ 90 seconds)

A short video for someone who meets the project for the first time: how it is used and where every
feature is, on the **lecturer** side (laptop, 1280×720) and the **student** side (phone, 390×844).
It is recorded from the real app on `http://localhost:5000` with the demo data (invented names only).

**Record again (one command, from `attendance/`, with the normal server stopped):**

```bat
pip install -r requirements-video.txt
python -m playwright install ffmpeg
python tools/record_tutorial.py
```

Output: `attendance/tutorial_video/tutorial.mp4` (git-ignored). The script backs up `attendance.db`, runs its
own server, records, joins the clips with ffmpeg and **restores the database**. If the demo accounts are
missing, run `python tools/reset_demo.py` first. Nothing secret is shown: no tunnel address
(`PUBLIC_BASE_URL=http://localhost:5000`), the course key fields are hidden, no `.env`, no lecturer code.

| # | Who / screen | Caption (≤ 8 words) | What happens |
|---|---|---|---|
| 1 | Title card | נוכחות חכמה – מרצה וסטודנט | Opening |
| 2 | Lecturer – tab "📊 הקורס" | מרצה: הקורסים שלי וקוד ההצטרפות | The join code is pointed at, then "📋 העתק קוד" |
| 3 | Student (phone) – login → home | סטודנט: התחברות · הצטרפות לקורס עם הקוד מהמרצה · בוחרים את השם מרשימת הקורס | Logs in, types the course code, picks the name |
| 4 | Lecturer – tab "🎓 הרצאה" → projector | מרצה: פותחים הרצאה חדשה · מסך המקרן: QR נוכחות שמתחלף כל 10 שניות | New lecture, then the projector |
| 5 | Student (phone) – scan page | בפועל סורקים את הקוד במצלמה · נרשמת לנוכחות ✔ | The real check-in with a valid token (the function the camera calls) |
| 6 | Lecturer – headcount + trust | ספירת אנשים מתמונה, או הזנה ידנית · בדיקת אמינות: ירוק, צהוב או אדום | Count entered, trust turns green |
| 7a | Student (phone) | סטודנט: שולח שאלה ועונה לסקר | Sends a question, votes in the poll |
| 7b | Lecturer | המרצה רואה את השאלות ואת תוצאות הסקר | Questions card + poll bars |
| 8 | Lecturer – lecture summary | סיכום הרצאה מהקלטה או תמליל (AI) | AI summary (made from a short demo transcript) |
| 9a | Student (phone) – assignment | מטלה: הסטודנט מגיש מהטלפון | Submits a text answer |
| 9b | Lecturer – tab "📝 מטלות" | המרצה מריץ בדיקת AI ורואה ציון מוצע | Submissions + review with "ציון מוצע (AI) – רק למרצה" |
| 9c | Student (phone) | הסטודנט רואה משוב בלבד, בלי ציון | Own feedback, labelled "✨ נוצר על ידי AI – יש לבדוק" |
| 10 | Lecturer | דוח Excel, ו"🏠 דף הבית" תמיד למעלה | The Excel report button and the home link |

Notes: the lecture summary and the homework review are real Gemini calls, made between the clips so
each clip stays 6–8 seconds. In class the student scans the attendance QR with the phone camera; the
video calls the same function directly (a headless browser has no camera).
