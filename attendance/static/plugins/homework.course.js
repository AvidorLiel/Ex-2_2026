// Homework review (FR-29..FR-31) on the course dashboard (/course): create assignments (GitHub /
// PDF / free text), copy the student link (+ QR), close / delete, run the review, see all
// submissions. textContent only (no HTML from data).
ATT_ON("course", ({ cid, key }) => {
  const card = ATT_CARD("homeworkCard", "📝 מטלות");
  const H = { "X-Course-Key": key, "Content-Type": "application/json" };
  const api = (path, opts = {}) => fetch(`/api/courses/${cid}/assignments${path}`, { headers: H, ...opts })
    .then((r) => r.json());
  const el = (tag, text, cls) => {
    const e = document.createElement(tag);
    if (text !== undefined) e.textContent = text;
    if (cls) e.className = cls;
    return e;
  };
  const input = (id, label, type = "text") => {
    const l = el("label", label); l.htmlFor = id;
    const i = document.createElement(type === "textarea" ? "textarea" : "input");
    i.id = id;
    if (type !== "textarea") i.type = type; else { i.rows = 3; i.style.width = "100%"; }
    return [l, i];
  };
  // No horizontal scrolling: wrapping table on desktop, one card per submission on a phone.
  const st = el("style");
  st.textContent = `
#homeworkCard table.hw { width: 100%; table-layout: fixed; border-collapse: collapse; }
#homeworkCard table.hw td, #homeworkCard table.hw th { white-space: normal; overflow-wrap: anywhere; vertical-align: top;
  padding: 6px; border-bottom: 1px solid var(--border); text-align: right; }
#homeworkCard table.hw th { background: var(--sky-tint); color: var(--text); }
#homeworkCard .full { background: #F5FAFF; }
#homeworkCard .derr { color: var(--danger-text); font-weight: 600; min-height: 1.2em; margin: 4px 0; }
#homeworkCard input, #homeworkCard textarea, #homeworkCard select { max-width: 100%; box-sizing: border-box; }
@media (max-width: 700px) {
  #homeworkCard table.hw, #homeworkCard table.hw tbody, #homeworkCard table.hw tr, #homeworkCard table.hw td { display: block; width: 100%; }
  #homeworkCard table.hw thead { display: none; }
  #homeworkCard table.hw tr { border: 1px solid var(--border); border-radius: 10px; margin-bottom: 10px; padding: 6px; }
}`;
  card.appendChild(st);

  // ---------- deadline rules: same texts as the server (core/homework.py deadline_error) ----------
  const MONTHS = ["", "ינואר", "פברואר", "מרץ", "אפריל", "מאי", "יוני", "יולי", "אוגוסט", "ספטמבר", "אוקטובר", "נובמבר", "דצמבר"];
  const pad = (n) => String(n).padStart(2, "0");
  function israelNow() {                       // the course runs in Israel time
    const p = Object.fromEntries(new Intl.DateTimeFormat("en-GB", { timeZone: "Asia/Jerusalem", year: "numeric",
      month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hour12: false })
      .formatToParts(new Date()).map((x) => [x.type, x.value]));
    return { y: +p.year, m: +p.month, d: +p.day, hh: +p.hour % 24, mm: +p.minute };
  }
  function deadlineError(dateStr, timeStr) {
    if (!dateStr) return "יש לבחור תאריך הגשה.";
    const mt = /^(\d{4})-(\d{2})-(\d{2})$/.exec(dateStr);
    if (!mt) return "יש לבחור תאריך הגשה.";
    const y = +mt[1], mo = +mt[2], d = +mt[3];
    const day = new Date(Date.UTC(y, mo - 1, d));
    if (day.getUTCMonth() !== mo - 1 || day.getUTCDate() !== d) return `התאריך ${pad(d)}/${pad(mo)} לא קיים.`;
    if (!/^\d{2}:\d{2}$/.test(timeStr || "")) return "יש לבחור גם שעת הגשה.";
    const [hh, mm] = timeStr.split(":").map(Number);
    const n = israelNow();
    const today = Date.UTC(n.y, n.m - 1, n.d);
    if (y < n.y) return `השנה שבחרת (${y}) כבר עברה. אפשר לבחור מ-${n.y} ואילך.`;
    if (y === n.y && mo < n.m) return `החודש שבחרת (${MONTHS[mo]} ${y}) כבר עבר. אפשר לבחור מ${MONTHS[n.m]} ${n.y} ואילך.`;
    if (day.getTime() < today) return `היום שבחרת (${pad(d)}/${pad(mo)}/${y}) כבר עבר. היום ${pad(n.d)}/${pad(n.m)}/${n.y}.`;
    if (day.getTime() === today && hh * 60 + mm <= n.hh * 60 + n.mm)
      return `השעה שבחרת (${pad(hh)}:${pad(mm)}) כבר עברה. השעה עכשיו ${pad(n.hh)}:${pad(n.mm)} – יש לבחור שעה מאוחרת יותר.`;
    const lim = new Date(Date.UTC(n.y + 1, n.m - 1, n.d));
    if (lim.getUTCDate() !== n.d) lim.setUTCDate(0);         // 29/02 -> 28/02
    if (day.getTime() > lim.getTime())
      return `המועד שבחרת רחוק מדי. אפשר לבחור עד שנה קדימה – עד ${pad(lim.getUTCDate())}/${pad(lim.getUTCMonth() + 1)}/${lim.getUTCFullYear()}.`;
    return null;
  }

  // ---------- create form ----------
  const [lt, title] = input("hwTitle", "כותרת המטלה");
  title.maxLength = 120;
  const [lc, criteria] = input("hwCriteria", "קריטריונים לבדיקה (רובריקה)", "textarea");
  criteria.maxLength = 2000;
  const lk = el("label", "סוג ההגשה"); lk.htmlFor = "hwKind";
  const kind = el("select"); kind.id = "hwKind";
  [["github", "קישור למאגר GitHub"], ["pdf", "קובץ PDF"], ["text", "טקסט חופשי"]].forEach(([v, t]) => {
    const o = el("option", t); o.value = v; kind.appendChild(o);
  });
  const [ld, ddate] = input("hwDate", "תאריך הגשה", "date");
  const [lh, dtime] = input("hwTime", "שעת הגשה", "time");
  const n0 = israelNow();
  ddate.min = `${n0.y}-${pad(n0.m)}-${pad(n0.d)}`;                 // no past dates in the picker
  ddate.max = `${n0.y + 1}-${pad(n0.m)}-${pad(n0.d)}`;
  dtime.value = "23:59";
  const derr = el("p", "", "derr");                                  // live, red, under the field
  const check = () => { derr.textContent = deadlineError(ddate.value, dtime.value) || ""; };
  ddate.oninput = check; dtime.oninput = check;
  const createBtn = el("button", "➕ צור מטלה");
  const msg = el("p", "", "muted");
  const list = el("div");
  const detail = el("div");
  card.append(lt, title, lc, criteria, lk, kind, ld, ddate, lh, dtime, derr, createBtn, msg, list, detail);

  // Student links use PUBLIC_BASE_URL (the https tunnel address) when set, else this page's address.
  let base = location.origin;
  let current = [];
  fetch("/api/config").then((r) => r.json()).then((c) => { base = c.public_base_url || location.origin; loadList(); })
    .catch(() => {});
  function withQR(fn) {
    if (window.QRCode) return fn();
    const sc = document.createElement("script");
    sc.src = "https://cdnjs.cloudflare.com/ajax/libs/qrcodejs/1.0.0/qrcode.min.js";
    sc.onload = fn;
    document.head.appendChild(sc);
  }

  createBtn.onclick = async () => {
    const err = deadlineError(ddate.value, dtime.value);
    if (err) { derr.textContent = err; return; }
    if (current.some((a) => a.title === title.value.trim()) &&
        !confirm("כבר קיימת מטלה בשם הזה בקורס. ליצור בכל זאת?")) return;
    const d = await api("", { method: "POST", body: JSON.stringify({ title: title.value, criteria: criteria.value,
      kind: kind.value, deadline_date: ddate.value, deadline_time: dtime.value }) });
    msg.textContent = d.ok ? "המטלה נוצרה ✔" : d.error;
    if (!d.ok && d.code === "bad_deadline") derr.textContent = d.error;
    if (d.ok) { title.value = ""; criteria.value = ""; loadList(); }
  };

  // ---------- list of assignments ----------
  const KIND_TEXT = { github: "GitHub", pdf: "PDF", text: "טקסט חופשי" };
  async function loadList() {
    const d = await api("");
    if (!d.ok) { msg.textContent = d.error || "אין הרשאה"; return; }
    current = d.assignments;
    list.replaceChildren(...d.assignments.map((a) => {
      const box = el("div", undefined, "card");
      box.appendChild(el("b", `${a.title} · עד ${a.deadline.replace("T", " ").slice(0, 16)}`));
      box.appendChild(el("p", `סוג: ${KIND_TEXT[a.kind] || a.kind} · הגשות: ${a.submissions} · נבדקו: ${a.reviewed}` +
        (a.closed ? " · 🔒 סגורה" : ""), "muted"));
      const link = `${base}/homework/${a.id}`;
      const linkEl = el("input"); linkEl.type = "text"; linkEl.readOnly = true; linkEl.value = link; linkEl.dir = "ltr";
      const copy = el("button", "📋 העתק קישור", "secondary");
      copy.onclick = () => ATT_COPY(copy, link, linkEl);
      const qrBox = el("div");
      qrBox.style.margin = "8px 0";
      const qrBtn = el("button", "🔳 הצג QR להקרנה", "secondary");
      qrBtn.onclick = () => withQR(() => { qrBox.replaceChildren(); new QRCode(qrBox, { text: link, width: 220, height: 220 }); });
      const show = el("button", "הצג הגשות", "secondary");
      show.onclick = () => loadDetail(a.id);
      const run = el("button", "🔍 בדוק הגשות");
      run.onclick = async () => {
        run.disabled = true;
        run.textContent = "בודק... זה יכול לקחת כמה דקות";
        try {
          const r = await api(`/${a.id}/review`, { method: "POST" });
          if (r.ok) renderDetail(r); else msg.textContent = r.error;
        } catch { msg.textContent = "הבדיקה נכשלה (אין חיבור)"; }
        run.disabled = false;
        run.textContent = "🔍 בדוק הגשות";
        loadList();
      };
      const close = el("button", a.closed ? "🔓 פתח מטלה מחדש" : "🔒 סגור מטלה", "secondary");
      close.onclick = async () => {
        if (!a.closed && !confirm(`לסגור את "${a.title}"? סטודנטים לא יוכלו להגיש יותר.`)) return;
        await api(`/${a.id}/close`, { method: "POST", body: JSON.stringify({ closed: !a.closed }) });
        loadList();
      };
      const del = el("button", "🗑️ מחק מטלה", "secondary");
      del.onclick = async () => {
        if (!confirm(`למחוק את "${a.title}" ואת כל ההגשות שלה? אי אפשר לבטל.`)) return;
        await api(`/${a.id}`, { method: "DELETE" });
        detail.replaceChildren();
        loadList();
      };
      const row = el("div", undefined, "row");
      row.append(copy, qrBtn, show, run, close, del);
      box.append(linkEl, row, qrBox);
      return box;
    }));
  }

  // ---------- submissions: rank, name, status, short reason; "הצג ביקורת" expands the review ----------
  async function loadDetail(aid) {
    const d = await api(`/${aid}`);
    if (d.ok) renderDetail(d); else msg.textContent = d.error;
  }
  const short = (t) => (t && t.length > 140 ? t.slice(0, 140) + "…" : t || "");
  function fullReview(s) {
    const box = el("div");
    const r = s.review || {};
    const add = (label, v) => { if (v && (!Array.isArray(v) || v.length)) box.appendChild(el("p", `${label}: ${Array.isArray(v) ? v.join(" · ") : v}`)); };
    add("סיכום", r.summary); add("חוזקות", r.strengths); add("בעיות", r.issues); add("הצעות לשיפור", r.suggestions);
    add("נימוק הדירוג", s.reason); add("שגיאה", r.error);
    if (s.repo_url) { const a = el("a", "פתח מאגר GitHub"); a.href = s.repo_url; a.target = "_blank"; a.rel = "noopener"; box.appendChild(a); }
    if (s.text) box.appendChild(el("p", `טקסט: ${s.text}`));
    return box;
  }
  function renderDetail(d) {
    const table = el("table", undefined, "hw");
    const thead = el("thead"); const head = el("tr");
    ["דירוג", "שם", "מצב", "נימוק קצר", ""].forEach((h) => head.appendChild(el("th", h)));
    thead.appendChild(head);
    const tbody = el("tbody");
    d.submissions.forEach((s) => {
      const tr = el("tr");
      [s.rank ?? "—", s.name, s.status_text + (s.late_text ? ` · ${s.late_text}` : ""), short(s.reason || (s.review && s.review.summary))]
        .forEach((v) => tr.appendChild(el("td", String(v))));
      const td = el("td");
      const btn = el("button", "הצג ביקורת", "secondary");
      const full = el("tr", undefined, "full hidden");
      const ftd = el("td"); ftd.colSpan = 5; ftd.appendChild(fullReview(s)); full.appendChild(ftd);
      btn.onclick = () => { full.classList.toggle("hidden"); btn.textContent = full.classList.contains("hidden") ? "הצג ביקורת" : "הסתר ביקורת"; };
      td.appendChild(btn); tr.appendChild(td);
      tbody.append(tr, full);
    });
    table.append(thead, tbody);
    const wrap = el("div");
    wrap.append(el("h2", `הגשות: ${d.title}`), table);
    const c = d.comparison || {};
    if ((c.common_strengths || []).length) wrap.appendChild(el("p", "חוזקות נפוצות: " + c.common_strengths.join(" · ")));
    if ((c.recurring_mistakes || []).length) wrap.appendChild(el("p", "טעויות חוזרות: " + c.recurring_mistakes.join(" · ")));
    detail.replaceChildren(wrap);
  }

  loadList();
});
