// Feature 4 - lecture summary (FR-26..FR-28) on the lecturer page.
// Upload a recording (.mp3 .m4a .wav .mp4) or a transcript (.txt .vtt) -> Gemini summary.
// All server text is shown with textContent (never as HTML).
(function () {
  const SECTIONS = [
    ["topics", "נושאים מרכזיים"], ["key_concepts", "מושגי מפתח"], ["student_questions", "שאלות סטודנטים"],
    ["unclear_points", "נקודות לא ברורות"], ["pacing", "קצב ההרצאה"], ["action_items", "משימות להמשך"],
    ["teaching_feedback", "משוב להוראה"],
  ];
  const el = (tag, text, cls) => {
    const e = document.createElement(tag);
    if (text != null) e.textContent = text;
    if (cls) e.className = cls;
    return e;
  };

  ATT_ON("lecture", function (lec) {
    const card = ATT_CARD("summaryCard", "סיכום הרצאה");
    while (card.childNodes.length > 1) card.removeChild(card.lastChild);   // keep the <h2>
    card.appendChild(el("p", "העלו הקלטה (mp3, m4a, wav, mp4 - עד 100MB) או תמליל מ-Zoom/Meet (txt, vtt - עד 2MB). " +
      "הקובץ לא נשמר בשרת; נשמר רק הסיכום.", "muted"));
    const file = document.createElement("input");
    file.type = "file";
    file.accept = ".mp3,.m4a,.wav,.mp4,.txt,.vtt";
    const btn = el("button", "סכם הרצאה");
    const msg = el("p", "", "muted");
    const out = el("div");
    const md = el("a", "⬇️ הורד .md", "btn hidden");
    md.href = `/api/summary/${encodeURIComponent(lec.sid)}.md?key=${encodeURIComponent(lec.key)}`;
    [file, btn, msg, out, md].forEach((e) => card.appendChild(e));

    function show(d) {
      out.replaceChildren();
      if (!d || !d.summary) { md.classList.add("hidden"); return; }
      out.appendChild(el("p", "✨ נוצר על ידי AI – יש לבדוק", "hint"));   // AI content is always labelled
      SECTIONS.forEach(([key, title]) => {
        out.appendChild(el("h3", title));
        const ul = el("ul");
        (d.summary[key] || []).forEach((x) => ul.appendChild(el("li", x)));
        out.appendChild(ul);
      });
      const src = d.source_type === "recording" ? "הקלטה" : "תמליל";
      msg.textContent = `סיכום מתוך ${src}` + (d.created_at ? ` · ${d.created_at.replace("T", " ")}` : "") +
        (d.duration_seconds != null ? ` · ${d.duration_seconds} שניות` : "");
      md.classList.remove("hidden");
    }

    const headers = { "X-Admin-Key": lec.key };
    fetch(`/api/summary/${encodeURIComponent(lec.sid)}`, { headers })
      .then((r) => r.json()).then((d) => { if (d.ok) show(d); }).catch(() => {});

    btn.onclick = async function () {
      if (!file.files.length) { msg.textContent = "בחרו קובץ הקלטה או תמליל."; return; }
      const fd = new FormData();
      fd.append("file", file.files[0]);
      btn.disabled = true;
      msg.textContent = "מסכם... זה יכול לקחת כמה דקות";
      try {
        const r = await fetch(`/api/summary/${encodeURIComponent(lec.sid)}`, { method: "POST", headers, body: fd });
        let d = null;
        try { d = await r.json(); } catch (e) { d = null; }
        if (!r.ok || !d || !d.ok) {
          msg.textContent = (d && d.error) || (r.status === 413 ? "הקובץ גדול מדי." : `הסיכום נכשל (שגיאה ${r.status}). נסו שוב.`);
          return;
        }
        show(d);
      } catch (e) {
        msg.textContent = "אין חיבור לשרת. בדקו את החיבור ונסו שוב.";
      } finally {
        btn.disabled = false;
      }
    };
  });
})();
