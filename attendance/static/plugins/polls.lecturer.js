// Quick polls - lecturer page (SRS FR-23..FR-25): open a poll, live result bars, close it,
// list of past polls. User text is always set with textContent (never innerHTML).
(function () {
  const STYLE = `
.poll-opt { display: flex; gap: 6px; margin-bottom: 6px; }
.poll-opt input { flex: 1; }
.poll-opt button { min-width: 44px; min-height: 44px; margin: 0; }
.poll-q { font-weight: 700; margin: 10px 0 6px; }
.poll-bar { margin: 6px 0; }
.poll-bar .lbl { display: flex; justify-content: space-between; gap: 8px; font-size: .95rem; }
.poll-bar .track { height: 14px; background: var(--sky-tint); border-radius: 7px; overflow: hidden; }
.poll-bar .fill { height: 100%; background: var(--primary); transition: width .5s; }
.poll-past { border-top: 1px solid var(--sky-tint); margin-top: 10px; padding-top: 6px; }
`;
  function injectStyle() {
    if (document.getElementById("pollsStyle")) return;
    const st = document.createElement("style");
    st.id = "pollsStyle";
    st.textContent = STYLE;
    document.head.appendChild(st);
  }

  // Render result bars of one poll into `box` (DOM nodes + textContent only).
  function renderBars(box, poll) {
    const q = document.createElement("div");
    q.className = "poll-q";
    q.textContent = poll.question;
    box.appendChild(q);
    poll.options.forEach((o) => {
      const row = document.createElement("div");
      row.className = "poll-bar";
      const lbl = document.createElement("div");
      lbl.className = "lbl";
      const t = document.createElement("span");
      t.textContent = o.text;
      const n = document.createElement("span");
      n.textContent = o.votes + " (" + o.percent + "%)";
      lbl.append(t, n);
      const track = document.createElement("div");
      track.className = "track";
      const fill = document.createElement("div");
      fill.className = "fill";
      fill.style.width = o.percent + "%";
      track.appendChild(fill);
      row.append(lbl, track);
      box.appendChild(row);
    });
    const tot = document.createElement("div");
    tot.className = "muted";
    tot.textContent = "סה\"כ קולות: " + poll.total;
    box.appendChild(tot);
  }

  let timer = null;
  ATT_ON("lecture", ({ sid, key }) => {
    if (!sid || !key) return;
    injectStyle();
    const card = ATT_CARD("pollsCard", "סקר מהיר");
    while (card.children.length > 1) card.removeChild(card.lastChild);   // keep the <h2>
    const H = { "Content-Type": "application/json", "X-Admin-Key": key };
    const base = "/api/polls/" + encodeURIComponent(sid);

    // --- form: question + 2..5 options ---
    const form = document.createElement("div");
    const ql = document.createElement("label");
    ql.textContent = "שאלה";
    const qIn = document.createElement("input");
    qIn.type = "text"; qIn.maxLength = 200; qIn.placeholder = "למשל: מה היה הכי ברור היום?";
    const ol = document.createElement("label");
    ol.textContent = "אפשרויות (2-5)";
    ol.style.marginTop = "10px";
    const opts = document.createElement("div");
    const addBtn = document.createElement("button");
    addBtn.className = "secondary"; addBtn.textContent = "+ הוסף אפשרות";
    const openBtn = document.createElement("button");
    openBtn.textContent = "פתח סקר";
    const msg = document.createElement("div");
    msg.className = "msg";

    function refreshOptButtons() {
      const rows = opts.querySelectorAll(".poll-opt");
      rows.forEach((r) => { r.querySelector("button").disabled = rows.length <= 2; });
      addBtn.disabled = rows.length >= 5;
    }
    function addOption() {
      const row = document.createElement("div");
      row.className = "poll-opt";
      const inp = document.createElement("input");
      inp.type = "text"; inp.maxLength = 80; inp.placeholder = "אפשרות";
      const rm = document.createElement("button");
      rm.className = "secondary"; rm.textContent = "✕"; rm.title = "הסר אפשרות";
      rm.onclick = () => { row.remove(); refreshOptButtons(); };
      row.append(inp, rm);
      opts.appendChild(row);
      refreshOptButtons();
    }
    addOption(); addOption();
    addBtn.onclick = () => addOption();
    form.append(ql, qIn, ol, opts, addBtn, openBtn);

    // --- live results of the active poll + past polls ---
    const live = document.createElement("div");
    const closeBtn = document.createElement("button");
    closeBtn.className = "danger hidden"; closeBtn.textContent = "סגור סקר";
    const pastTitle = document.createElement("div");
    pastTitle.className = "muted hidden"; pastTitle.textContent = "סקרים קודמים";
    pastTitle.style.marginTop = "12px";
    const past = document.createElement("div");
    card.append(form, live, closeBtn, msg, pastTitle, past);

    function show(text, ok) { msg.textContent = text; msg.className = "msg " + (ok ? "ok" : "bad"); }

    let activeId = null;
    async function refresh() {
      try {
        const r = await fetch(base + "/results", { headers: H });
        if (!r.ok) return;
        const d = await r.json();
        const act = d.polls.find((p) => p.active);
        activeId = act ? act.id : null;
        live.replaceChildren();
        if (act) renderBars(live, act);
        closeBtn.classList.toggle("hidden", !act);
        form.classList.toggle("hidden", !!act);
        past.replaceChildren();
        const old = d.polls.filter((p) => !p.active).reverse();
        pastTitle.classList.toggle("hidden", !old.length);
        old.forEach((p) => {
          const b = document.createElement("div");
          b.className = "poll-past";
          renderBars(b, p);
          past.appendChild(b);
        });
      } catch (e) { /* network hiccup: the next tick retries */ }
    }

    openBtn.onclick = async () => {
      const inputs = Array.from(opts.querySelectorAll("input"));
      const options = inputs.map((i) => i.value.trim());
      // Errors under the field they belong to (never one generic line under the button).
      const q = qIn.value.trim();
      if (!q) return ATT_FIELD_ERROR(qIn, "חסרה שאלה");
      if (q.length > 200) return ATT_FIELD_ERROR(qIn, `השאלה ארוכה מדי (${q.length}/200 תווים)`);
      const empty = inputs.find((i) => !i.value.trim());
      if (empty) return ATT_FIELD_ERROR(empty, "האפשרות ריקה – מלאו אותה או מחקו אותה");
      if (options.length < 2) return ATT_FIELD_ERROR(inputs[inputs.length - 1] || qIn, "צריך לפחות 2 אפשרויות");
      const dup = inputs.find((i, k) => options.indexOf(options[k]) !== k);
      if (dup) return ATT_FIELD_ERROR(dup, "האפשרות הזו כבר קיימת");
      try {
        const r = await fetch(base, { method: "POST", headers: H,
          body: JSON.stringify({ question: qIn.value.trim(), options }) });
        const d = await r.json();
        if (!d.ok) return ATT_FIELD_ERROR(qIn, d.error);
        show("הסקר נפתח - הסטודנטים רואים אותו עכשיו.", true);
        qIn.value = "";
        opts.querySelectorAll("input").forEach((i) => { i.value = ""; });
        refresh();
      } catch (e) { show("אין חיבור לשרת. נסו שוב.", false); }
    };
    closeBtn.onclick = async () => {
      if (activeId == null) return;
      try {
        const r = await fetch(base + "/" + activeId + "/close", { method: "POST", headers: H });
        const d = await r.json();
        show(d.ok ? "הסקר נסגר." : d.error, !!d.ok);
        refresh();
      } catch (e) { show("אין חיבור לשרת. נסו שוב.", false); }
    };

    refresh();
    if (timer) clearInterval(timer);
    timer = setInterval(refresh, 2000);
  });
})();
