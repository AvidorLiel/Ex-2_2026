// Homework review (FR-29..FR-31) in the "📝 מטלות" tab of the lecturer page: "➕ מטלה חדשה" opens
// the form (GitHub / PDF / free text), copy the student link (+ QR), close / delete, run the review,
// and the submissions open INSIDE their own assignment card. textContent only (no HTML from data).
ATT_ON("course", ({ cid, key }) => {
  const card = ATT_CARD("homeworkCard", "📝 מטלות", "hwArea");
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
    if (type !== "textarea") i.type = type; else i.rows = 3;
    return [l, i];
  };
  // No horizontal scrolling: wrapping table on desktop, one card per submission on a phone.
  const st = el("style");
  st.textContent = `
#homeworkCard table.hw { width: 100%; table-layout: fixed; border-collapse: collapse; }
#homeworkCard table.hw td, #homeworkCard table.hw th { white-space: normal; overflow-wrap: anywhere; vertical-align: top;
  padding: 6px; border-bottom: 1px solid var(--border); text-align: right; }
#homeworkCard table.hw th { background: var(--sky-tint); color: var(--text); position: sticky; top: 0; }
#homeworkCard table.hw tbody tr:nth-child(4n+3) td { background: #F5FAFF; }
#homeworkCard .full td { background: #F5FAFF; }
#homeworkCard .dt { display: grid; gap: 0 12px; grid-template-columns: 1fr; }
@media (min-width: 600px) { #homeworkCard .dt { grid-template-columns: 1fr 1fr; } }
#homeworkCard .sub-area:empty { display: none; }
#homeworkCard .sub-area { margin-top: 10px; border-top: 2px solid var(--border); padding-top: 10px; }
@media (max-width: 700px) {
  #homeworkCard table.hw, #homeworkCard table.hw tbody, #homeworkCard table.hw tr, #homeworkCard table.hw td { display: block; width: 100%; }
  #homeworkCard table.hw thead { display: none; }
  #homeworkCard table.hw tr { border: 1px solid var(--border); border-radius: 10px; margin-bottom: 10px; padding: 6px; }
  #homeworkCard table.hw td { border: 0; }
  #homeworkCard table.hw td[data-label]::before { content: attr(data-label) ": "; color: var(--text-muted); font-weight: 600; }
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

  // Readable Hebrew line under the pickers (a picker may show MM/DD and be misread):
  // "יום שישי, 11 בדצמבר 2026, 23:59".
  function hebrewDate(dateStr, timeStr) {
    const mt = /^(\d{4})-(\d{2})-(\d{2})$/.exec(dateStr || "");
    if (!mt) return "";
    const day = new Date(Date.UTC(+mt[1], +mt[2] - 1, +mt[3]));
    const txt = new Intl.DateTimeFormat("he-IL", { weekday: "long", day: "numeric", month: "long", year: "numeric",
      timeZone: "UTC" }).format(day);
    return txt + (/^\d{2}:\d{2}$/.test(timeStr || "") ? `, ${timeStr}` : "");
  }
  const DEFAULT_CRITERIA = "נכונות, שלמות, בהירות, הצעות לשיפור";   // same as the server (core/homework.py)
  const normTitle = (t) => (t || "").split(/\s+/).filter(Boolean).join(" ");

  // ---------- "➕ מטלה חדשה" opens the form (the form is not always shown) ----------
  const newBtn = el("button", "➕ מטלה חדשה");
  newBtn.type = "button";
  const form = el("div", undefined, "card hidden");
  const [lt, title] = input("hwTitle", "כותרת המטלה");
  title.maxLength = 200;                                   // longer than 120 -> a clear message, not a silent cut
  const [lc, criteria] = input("hwCriteria", "קריטריונים לבדיקה (רובריקה) – לא חובה", "textarea");
  criteria.maxLength = 2000;
  criteria.placeholder = `אם משאירים ריק, הבדיקה לפי: ${DEFAULT_CRITERIA}`;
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
  const dt = el("div", undefined, "dt");
  const dBox = el("div"); dBox.append(ld, ddate);
  const tBox = el("div"); tBox.append(lh, dtime);
  dt.append(dBox, tBox);
  const human = el("p", "", "form-hint");                           // the readable Hebrew date
  human.id = "hwDateText";
  const derr = el("p", "", "field-error derr");                      // live, red, under the date fields
  derr.setAttribute("role", "alert");
  const check = () => {
    human.textContent = hebrewDate(ddate.value, dtime.value) ? `📅 ${hebrewDate(ddate.value, dtime.value)}` : "";
    derr.textContent = deadlineError(ddate.value, dtime.value) || "";
  };
  ddate.oninput = check; dtime.oninput = check;
  const createBtn = el("button", "צור מטלה");
  const cancelBtn = el("button", "ביטול", "tertiary");
  cancelBtn.type = "button";
  form.append(lt, title, lc, criteria, lk, kind, dt, human, derr, createBtn, cancelBtn);
  const done = el("p", "", "hint hidden");
  const list = el("div");
  card.append(newBtn, form, done, list);
  newBtn.onclick = () => { form.classList.remove("hidden"); newBtn.classList.add("hidden"); title.focus(); };
  cancelBtn.onclick = () => { form.classList.add("hidden"); newBtn.classList.remove("hidden"); };

  // Student links use PUBLIC_BASE_URL (the https tunnel address) when set, else this page's address.
  let base = location.origin;
  let current = [];
  let openAid = null;                                               // only one assignment open at a time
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
    const t = normTitle(title.value);
    // Each message goes under its own field (and disappears when the field is edited).
    if (!t) return ATT_FIELD_ERROR(title, "חסרה כותרת");
    if (t.length > 120) return ATT_FIELD_ERROR(title, `הכותרת ארוכה מדי (${t.length}/120 תווים)`);
    if (current.some((a) => normTitle(a.title) === t))
      return ATT_FIELD_ERROR(title, `כבר יש מטלה בשם '${t}' בקורס הזה. תנו לה שם אחר, למשל '${t} – מועד ב'.`);
    const err = deadlineError(ddate.value, dtime.value);
    if (err) { derr.textContent = err; ddate.focus(); return; }
    const d = await api("", { method: "POST", body: JSON.stringify({ title: t, criteria: criteria.value,
      kind: kind.value, deadline_date: ddate.value, deadline_time: dtime.value }) });
    if (!d.ok) {
      if (d.field === "deadline") derr.textContent = d.error;
      else ATT_FIELD_ERROR(d.field === "criteria" ? criteria : title, d.error);
      return;
    }
    title.value = ""; criteria.value = "";
    form.classList.add("hidden"); newBtn.classList.remove("hidden");
    done.textContent = `המטלה '${t}' נוצרה. שלחו לסטודנטים את הקישור שלה.`;
    done.classList.remove("hidden");
    loadList();
  };

  // ---------- list of assignments ----------
  const KIND_TEXT = { github: "GitHub", pdf: "PDF", text: "טקסט חופשי" };
  async function loadList() {
    const d = await api("");
    if (!d.ok) { done.textContent = d.error || "אין הרשאה"; done.classList.remove("hidden"); return; }
    current = d.assignments;
    if (!d.assignments.length) {
      list.replaceChildren(el("p", "עדיין אין מטלות בקורס. לחצו '➕ מטלה חדשה' כדי ליצור את הראשונה.", "hint"));
      return;
    }
    list.replaceChildren(...d.assignments.map((a) => {
      const box = el("div", undefined, "card" + (a.id === openAid ? " is-open" : ""));
      box.appendChild(el("h3", a.title));
      box.appendChild(el("p", `עד ${hebrewDate(a.deadline.slice(0, 10), a.deadline.slice(11, 16))} · סוג: ${KIND_TEXT[a.kind] || a.kind}` +
        ` · הגשות: ${a.submissions} · נבדקו: ${a.reviewed}` + (a.closed ? " · 🔒 סגורה" : ""), "muted"));
      const link = `${base}/homework/${a.id}`;
      const linkEl = el("input"); linkEl.type = "text"; linkEl.readOnly = true; linkEl.value = link; linkEl.dir = "ltr";
      linkEl.setAttribute("aria-label", "קישור המטלה לסטודנטים");
      const copy = el("button", "📋 העתק קישור", "secondary");
      copy.onclick = () => ATT_COPY(copy, link, linkEl);
      const qrBox = el("div");
      const qrBtn = el("button", "🔳 הצג QR להקרנה", "tertiary");
      qrBtn.onclick = () => withQR(() => { qrBox.replaceChildren(); new QRCode(qrBox, { text: link, width: 220, height: 220 }); });
      const subs = el("div", undefined, "sub-area");                // submissions open HERE, inside this card
      const show = el("button", a.id === openAid ? "הסתר הגשות" : "הצג הגשות", "tertiary");
      show.onclick = () => {
        if (openAid === a.id) { openAid = null; loadList(); return; }
        openAid = a.id;
        loadList();
      };
      const run = el("button", "🔍 בדוק הגשות");
      run.onclick = async () => {
        run.disabled = true;
        run.textContent = "בודק... זה יכול לקחת כמה דקות";
        try {
          const r = await api(`/${a.id}/review`, { method: "POST" });
          if (r.ok) openAid = a.id;
          else ATT_FIELD_ERROR(run, r.error);
        } catch { ATT_FIELD_ERROR(run, "הבדיקה נכשלה (אין חיבור)"); }
        run.disabled = false;
        run.textContent = "🔍 בדוק הגשות";
        loadList();
      };
      const close = el("button", a.closed ? "🔓 פתח מטלה מחדש" : "🔒 סגור מטלה", "tertiary");
      close.onclick = async () => {
        if (!a.closed && !confirm(`לסגור את "${a.title}"? סטודנטים לא יוכלו להגיש יותר.`)) return;
        await api(`/${a.id}/close`, { method: "POST", body: JSON.stringify({ closed: !a.closed }) });
        loadList();
      };
      const del = el("button", "🗑️ מחק מטלה", "danger");
      del.onclick = async () => {
        if (!confirm(`למחוק את "${a.title}" ואת כל ההגשות שלה? אי אפשר לבטל.`)) return;
        await api(`/${a.id}`, { method: "DELETE" });
        if (openAid === a.id) openAid = null;
        loadList();
      };
      const row = el("div", undefined, "row");
      row.append(copy, qrBtn, show, run, close, del);
      box.append(linkEl, row, qrBox, subs);
      if (a.id === openAid) loadDetail(a.id, subs);
      return box;
    }));
  }

  // ---------- submissions: rank, name, status, short reason; "הצג ביקורת" expands the review ----------
  async function loadDetail(aid, area) {
    const d = await api(`/${aid}`);
    if (d.ok) renderDetail(d, area); else area.replaceChildren(el("p", d.error, "field-error"));
  }
  const short = (t) => (t && t.length > 140 ? t.slice(0, 140) + "…" : t || "");
  function fullReview(s) {
    const box = el("div");
    const r = s.review || {};
    if (!s.review || s.status === "pending") {                       // not reviewed yet -> say what to do
      box.appendChild(el("p", "ההגשה עוד לא נבדקה. לחצו '🔍 בדוק הגשות' כדי לבדוק.", "hint"));
    }
    const add = (label, v) => { if (v && (!Array.isArray(v) || v.length)) box.appendChild(el("p", `${label}: ${Array.isArray(v) ? v.join(" · ") : v}`)); };
    if (r.score !== undefined && r.score !== null) add("ציון מוצע (AI) – רק למרצה", `${r.score}/100`);
    add("סיכום", r.summary); add("חוזקות", r.strengths); add("בעיות", r.issues); add("הצעות לשיפור", r.suggestions);
    add("נימוק הדירוג", s.reason); add("שגיאה", r.error);
    if (r.summary || (r.strengths || []).length) box.appendChild(el("p", "✨ נוצר על ידי AI – יש לבדוק", "hint"));
    if (s.repo_url) { const a = el("a", "פתח מאגר GitHub"); a.href = s.repo_url; a.target = "_blank"; a.rel = "noopener"; box.appendChild(a); }
    if (s.text) box.appendChild(el("p", `טקסט: ${s.text}`));
    return box;
  }
  function renderDetail(d, area) {
    if (!d.submissions.length) {
      area.replaceChildren(el("p", "עדיין אין הגשות. שלחו לסטודנטים את הקישור או הקרינו את ה-QR.", "hint"));
      return;
    }
    const table = el("table", undefined, "hw");
    const thead = el("thead"); const head = el("tr");
    const LABELS = ["דירוג", "שם", "מצב", "נימוק קצר", ""];
    LABELS.forEach((h) => head.appendChild(el("th", h)));
    thead.appendChild(head);
    const tbody = el("tbody");
    d.submissions.forEach((s) => {
      const tr = el("tr");
      [s.rank ?? "—", s.name, s.status_text + (s.late_text ? ` · ${s.late_text}` : ""), short(s.reason || (s.review && s.review.summary))]
        .forEach((v, i) => { const td = el("td", String(v)); td.dataset.label = LABELS[i]; tr.appendChild(td); });
      const td = el("td");
      const btn = el("button", "הצג ביקורת", "tertiary");
      const full = el("tr", undefined, "full hidden");
      const ftd = el("td"); ftd.colSpan = 5; ftd.appendChild(fullReview(s)); full.appendChild(ftd);
      btn.onclick = () => { full.classList.toggle("hidden"); btn.textContent = full.classList.contains("hidden") ? "הצג ביקורת" : "הסתר ביקורת"; };
      td.appendChild(btn); tr.appendChild(td);
      tbody.append(tr, full);
    });
    table.append(thead, tbody);
    const wrap = el("div");
    wrap.append(el("h3", `הגשות: ${d.title}`), table);
    const c = d.comparison || {};
    if ((c.common_strengths || []).length) wrap.appendChild(el("p", "חוזקות נפוצות: " + c.common_strengths.join(" · ")));
    if ((c.recurring_mistakes || []).length) wrap.appendChild(el("p", "טעויות חוזרות: " + c.recurring_mistakes.join(" · ")));
    area.replaceChildren(wrap);
  }

  loadList();
});
