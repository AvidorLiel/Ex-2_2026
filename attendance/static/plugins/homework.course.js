// Homework review (FR-29..FR-31) on the course dashboard (/course): create assignments,
// copy the student link, run the review, see all submissions. textContent only (no HTML from data).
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

  // ---------- create form ----------
  const [lt, title] = input("hwTitle", "כותרת המטלה");
  title.maxLength = 120;
  const [lc, criteria] = input("hwCriteria", "קריטריונים לבדיקה (רובריקה)", "textarea");
  criteria.maxLength = 2000;
  const [ld, deadline] = input("hwDeadline", "מועד אחרון (תאריך ושעה)", "datetime-local");
  // The picker allows only the future and at most one year ahead (the server checks it too).
  const pad = (n) => String(n).padStart(2, "0");
  const local = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
  const now = new Date();
  deadline.min = local(now);
  deadline.max = local(new Date(now.getTime() + 365 * 24 * 3600 * 1000)).slice(0, 10) + "T23:59";

  // Student links are built from PUBLIC_BASE_URL (the https tunnel address) when it is set,
  // like the projector's join QR; otherwise from this page's address.
  let base = location.origin;
  fetch("/api/config").then((r) => r.json()).then((c) => { base = c.public_base_url || location.origin; loadList(); })
    .catch(() => {});
  // QR codes for projecting a link (same library as the projector page).
  function withQR(fn) {
    if (window.QRCode) return fn();
    const sc = document.createElement("script");
    sc.src = "https://cdnjs.cloudflare.com/ajax/libs/qrcodejs/1.0.0/qrcode.min.js";
    sc.onload = fn;
    document.head.appendChild(sc);
  }
  const createBtn = el("button", "➕ צור מטלה");
  const msg = el("p", "", "muted");
  const list = el("div");
  const detail = el("div");
  card.append(lt, title, lc, criteria, ld, deadline, createBtn, msg, list, detail);

  createBtn.onclick = async () => {
    const d = await api("", { method: "POST",
      body: JSON.stringify({ title: title.value, criteria: criteria.value, deadline: deadline.value }) });
    msg.textContent = d.ok ? "המטלה נוצרה ✔" : d.error;
    if (d.ok) { title.value = ""; criteria.value = ""; loadList(); }
  };

  // ---------- list of assignments ----------
  async function loadList() {
    const d = await api("");
    if (!d.ok) { msg.textContent = d.error || "אין הרשאה"; return; }
    list.replaceChildren(...d.assignments.map((a) => {
      const box = el("div", undefined, "card");
      box.appendChild(el("b", a.title));
      box.appendChild(el("p", `מועד אחרון: ${a.deadline.replace("T", " ")} · הגשות: ${a.submissions} · נבדקו: ${a.reviewed}`, "muted"));
      const link = `${base}/homework/${a.id}`;
      const linkEl = el("input"); linkEl.type = "text"; linkEl.readOnly = true; linkEl.value = link; linkEl.dir = "ltr";
      const copy = el("button", "📋 העתק קישור", "secondary");
      const qrBox = el("div");
      qrBox.style.margin = "8px 0";
      const qrBtn = el("button", "🔳 הצג QR להקרנה", "secondary");
      qrBtn.onclick = () => withQR(() => {
        qrBox.replaceChildren();
        new QRCode(qrBox, { text: link, width: 220, height: 220 });
      });
      copy.onclick = () => { linkEl.select(); (navigator.clipboard ? navigator.clipboard.writeText(link) : Promise.reject())
        .then(() => { copy.textContent = "הועתק ✔"; }).catch(() => document.execCommand("copy")); };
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
      const row = el("div", undefined, "row");
      row.append(copy, show, run);
      box.append(linkEl, row, qrBox);
      row.appendChild(qrBtn);
      return box;
    }));
  }

  // ---------- submissions table ----------
  async function loadDetail(aid) {
    const d = await api(`/${aid}`);
    if (d.ok) renderDetail(d); else msg.textContent = d.error;
  }
  function renderDetail(d) {
    const head = el("tr");
    ["דירוג", "שם", "מצב", "סיבה", "סיכום הבדיקה", "מאגר"].forEach((h) => head.appendChild(el("th", h)));
    const rows = d.submissions.map((s) => {
      const tr = el("tr");
      const a = el("a", "GitHub"); a.href = s.repo_url; a.target = "_blank"; a.rel = "noopener";
      [s.rank ?? "", s.name, s.status_text + (s.late_text ? ` · ${s.late_text}` : ""), s.reason || "", (s.review && s.review.summary) || ""].forEach((v) => tr.appendChild(el("td", v)));
      const td = el("td"); td.appendChild(a); tr.appendChild(td);
      return tr;
    });
    const table = el("table", undefined, "sheet");
    const thead = el("thead"); thead.appendChild(head);
    const tbody = el("tbody"); tbody.append(...rows);
    table.append(thead, tbody);
    const wrap = el("div", undefined, "sheet-card");
    wrap.append(el("h2", `הגשות: ${d.title}`), table);
    const c = d.comparison || {};
    if ((c.common_strengths || []).length) wrap.appendChild(el("p", "חוזקות נפוצות: " + c.common_strengths.join(" · ")));
    if ((c.recurring_mistakes || []).length) wrap.appendChild(el("p", "טעויות חוזרות: " + c.recurring_mistakes.join(" · ")));
    detail.replaceChildren(wrap);
  }

  loadList();
});
