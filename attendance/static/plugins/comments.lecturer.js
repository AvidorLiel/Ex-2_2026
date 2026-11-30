// Feature 2 - live comments, lecturer side (FR-21): live list (every 3 s), "mark answered",
// and a "show on projector" toggle. User text goes on the page only via textContent.
(function () {
  let cur = null, timer = null;
  let showAnswered = false;   // toggle: answered questions are hidden by default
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
        "#commentsCard input[type=checkbox]{width:24px;height:24px}";
      card.appendChild(style);
      const label = document.createElement("label");
      const proj = document.createElement("input");
      proj.type = "checkbox";
      proj.id = "commentsProj";
      const lt = document.createElement("span");
      lt.textContent = "הצג במקרן (שמות אנונימיים מוסתרים)";
      label.append(proj, lt);
      // Answered questions are hidden by default (never deleted: the Excel keeps them all).
      const label2 = document.createElement("label");
      const ans = document.createElement("input");
      ans.type = "checkbox";
      ans.id = "commentsShowAnswered";
      const lt2 = document.createElement("span");
      lt2.textContent = "הצג גם שאלות שנענו";
      label2.append(ans, lt2);
      ans.onchange = () => { showAnswered = ans.checked; load(); };
      const list = document.createElement("div");
      list.id = "commentsList";
      card.append(label, label2, list);
      proj.onchange = () => call("/projector", { on: proj.checked }).then(load).catch(() => {});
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
    document.getElementById("commentsProj").checked = !!d.projector;
    const list = document.getElementById("commentsList");
    list.replaceChildren();
    const hidden = d.items.filter((c) => c.answered).length;
    if (!showAnswered) d.items = d.items.filter((c) => !c.answered);
    if (!showAnswered && hidden) {
      const h = document.createElement("div");
      h.className = "muted";
      h.textContent = `${hidden} שאלות שנענו מוסתרות`;
      list.appendChild(h);
    }
    if (!d.items.length) {
      const e = document.createElement("div");
      e.className = "muted";
      e.textContent = "עדיין אין שאלות.";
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
      const text = document.createElement("div");
      text.className = "cm-text";
      text.textContent = c.text;
      const btn = document.createElement("button");
      btn.className = "btn secondary";
      btn.textContent = c.answered ? "בטל סימון" : "סמן כנענה";
      btn.onclick = () => call("/" + c.id + "/answered", { answered: !c.answered }).then(load).catch(() => {});
      it.append(head, text, btn);
      list.appendChild(it);
    });
  }
})();
