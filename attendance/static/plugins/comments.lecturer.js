// Feature 2 - live comments, lecturer side (FR-21): live list (every 3 s), "mark answered",
// and a "show on projector" toggle. User text goes on the page only via textContent.
(function () {
  let cur = null, timer = null;
  let filter = "open";        // lecturer view: "open" (default) | "answered" | "all"
  ATT_ON("lecture", (lec) => {
    if (!lec || !lec.sid) return;
    cur = lec;
    const card = ATT_CARD("commentsCard", "שאלות מהכיתה");
    if (!card.dataset.built) {
      card.dataset.built = "1";
      const style = document.createElement("style");
      style.textContent = "#commentsCard .cm-item{border-top:1px solid var(--border);padding:10px 0}" +
        "#commentsCard .cm-item.done{opacity:.55}" +
        "#commentsCard .cm-text{white-space:pre-wrap;font-size:1.1rem;margin:4px 0}" +
        "#commentsCard .cm-badge{background:var(--sky);color:var(--navy);border-radius:999px;padding:2px 8px;font-size:.85rem}" +
        "#commentsCard button{min-height:44px}" +
        "#commentsCard label{display:flex;gap:8px;align-items:center;min-height:44px}" +
        "#commentsCard h3{font-size:1rem;margin:12px 0 4px}";
      card.appendChild(style);
      // (a) what the CLASS sees: a switch, separate from (b) the lecturer's own filter.
      const projBox = document.createElement("div");
      projBox.className = "card";
      const ph = document.createElement("h3");
      ph.textContent = "🖥️ מה הכיתה רואה";
      const sw = document.createElement("label");
      sw.className = "switch";
      const proj = document.createElement("button");
      proj.type = "button";
      proj.id = "commentsProj";
      proj.setAttribute("role", "switch");
      proj.setAttribute("aria-checked", "false");
      const lt = document.createElement("span");
      lt.textContent = "הצג שאלות על המקרן";
      const onBadge = document.createElement("span");
      onBadge.className = "badge hidden";
      onBadge.id = "commentsOnAir";
      onBadge.textContent = "מוצג עכשיו לכיתה";
      sw.append(proj, lt, onBadge);
      const hint = document.createElement("p");
      hint.className = "hint";
      hint.textContent = "הכיתה תראה את השאלות שלא נענו. שמות של שאלות אנונימיות מוסתרים.";
      projBox.append(ph, sw, hint);
      // (b) what only the LECTURER sees: filter tabs (answered questions are never deleted).
      const mine = document.createElement("h3");
      mine.textContent = "👁️ התצוגה שלי";
      const tabs = document.createElement("div");
      tabs.className = "chips";
      tabs.setAttribute("role", "group");
      tabs.id = "commentsFilter";
      [["open", "לא נענו"], ["answered", "נענו"], ["all", "הכול"]].forEach(([v, t]) => {
        const b = document.createElement("button");
        b.type = "button"; b.className = "chip"; b.dataset.f = v; b.dataset.label = t;
        b.setAttribute("aria-pressed", v === filter ? "true" : "false");
        b.textContent = t;
        b.onclick = () => { filter = v; load(); };
        tabs.appendChild(b);
      });
      const list = document.createElement("div");
      list.id = "commentsList";
      card.append(projBox, mine, tabs, list);
      proj.onclick = () => call("/projector", { on: proj.getAttribute("aria-checked") !== "true" }).then(load).catch(() => {});
    }
    load();
    if (!timer) timer = setInterval(load, 3000);
  });

  function call(path, body) {
    return fetch("/api/comments/" + encodeURIComponent(cur.sid) + path, {
      method: body ? "POST" : "GET",
      headers: { "X-Admin-Key": cur.key, "Content-Type": "application/json" },
      body: body ? JSON.stringify(body) : undefined,
    }).then((r) => r.json());
  }

  async function load() {
    if (!cur) return;
    let d;
    try { d = await call(""); } catch (e) { return; }
    if (!d.items) return;
    const on = !!d.projector;
    document.getElementById("commentsProj").setAttribute("aria-checked", on ? "true" : "false");
    document.getElementById("commentsOnAir").classList.toggle("hidden", !on);
    const list = document.getElementById("commentsList");
    list.replaceChildren();
    const nAns = d.items.filter((c) => c.answered).length, nOpen = d.items.length - nAns;
    document.querySelectorAll("#commentsFilter .chip").forEach((b) => {
      const n = b.dataset.f === "open" ? nOpen : b.dataset.f === "answered" ? nAns : d.items.length;
      b.textContent = `${b.dataset.label} (${n})`;
      b.setAttribute("aria-pressed", b.dataset.f === filter ? "true" : "false");
    });
    if (filter === "open") d.items = d.items.filter((c) => !c.answered);
    if (filter === "answered") d.items = d.items.filter((c) => c.answered);
    if (!d.items.length) {
      const e = document.createElement("p");
      e.className = "hint";
      e.textContent = filter === "answered" ? "עדיין אין שאלות שסומנו כנענו." :
        "עדיין אין שאלות. סטודנטים שנרשמו להרצאה יכולים לשלוח שאלה מהטלפון.";
      list.appendChild(e);
    }
    d.items.forEach((c) => {
      const it = document.createElement("div");
      it.className = "cm-item" + (c.answered ? " done" : "");
      const head = document.createElement("div");
      head.className = "row";
      const who = document.createElement("b");
      who.textContent = c.name;
      const time = document.createElement("span");
      time.className = "muted";
      time.textContent = c.time;
      head.append(who, time);
      if (c.anonymous) {
        const b = document.createElement("span");
        b.className = "cm-badge";
        b.textContent = "אנונימי לכיתה";
        head.appendChild(b);
      }
      if (c.answered) {
        const done = document.createElement("span");
        done.className = "badge ok";
        done.textContent = "נענה";
        head.appendChild(done);
      }
      const text = document.createElement("div");
      text.className = "cm-text";
      text.textContent = c.text;
      const btn = document.createElement("button");
      btn.className = "tertiary";
      btn.textContent = c.answered ? "בטל סימון" : "סמן כנענה";
      btn.onclick = () => call("/" + c.id + "/answered", { answered: !c.answered }).then(load).catch(() => {});
      it.append(head, text, btn);
      list.appendChild(it);
    });
  }
})();
