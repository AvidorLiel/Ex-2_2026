// Feature 2 - live comments, student side (FR-20). Shown only after a check-in to THIS lecture.
// User text is always put on the page with textContent (never innerHTML) - no XSS.
(function () {
  const MAX = 300;
  ATT_ON("checkin", ({ sid, name, device_id }) => {
    if (!sid) return;
    const card = ATT_CARD("commentsCard", "שאלות והערות");
    if (card.dataset.sid === sid) return;          // already built for this lecture
    card.dataset.sid = sid;
    while (card.children.length > 1) card.removeChild(card.lastChild);   // keep the <h2>

    const style = document.createElement("style");
    style.textContent = "#commentsCard textarea{width:100%;box-sizing:border-box;min-height:90px;font-size:1.05rem;" +
      "padding:10px;border-radius:10px;border:1px solid var(--border);font-family:inherit}" +
      "#commentsCard label{display:flex;gap:8px;align-items:center;min-height:44px}" +
      "#commentsCard input[type=checkbox]{width:24px;height:24px}" +
      "#commentsCard .cm-mine{margin:6px 0;padding:8px;background:var(--sky-tint);border-radius:8px;white-space:pre-wrap}";
    card.appendChild(style);

    const ta = document.createElement("textarea");
    ta.maxLength = MAX;
    ta.placeholder = "כתבו שאלה או הערה למרצה...";
    const counter = document.createElement("div");
    counter.className = "muted";
    const upd = () => { counter.textContent = ta.value.length + "/" + MAX; };
    ta.addEventListener("input", upd); upd();

    const label = document.createElement("label");
    const anon = document.createElement("input");
    anon.type = "checkbox";
    const lt = document.createElement("span");
    lt.textContent = "אנונימי לכיתה (המרצה עדיין רואה את השם)";
    label.append(anon, lt);

    const btn = document.createElement("button");
    btn.className = "btn big";
    btn.textContent = "שליחה";
    const msg = document.createElement("div");
    msg.className = "msg";
    const mine = document.createElement("div");
    card.append(ta, counter, label, btn, msg, mine);

    function show(text, ok) { msg.textContent = text; msg.className = "msg " + (ok ? "ok" : "bad"); }

    btn.onclick = async () => {
      const text = ta.value.trim();
      if (!text) return show("אי אפשר לשלוח הודעה ריקה.", false);
      btn.disabled = true;
      try {
        const r = await fetch("/api/comments/" + encodeURIComponent(sid), {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ name, device_id, text, anonymous: anon.checked }),
        });
        const d = await r.json();
        if (d.ok) {
          show(d.message || "נשלח ✔", true);
          ta.value = ""; upd();
          const p = document.createElement("div");
          p.className = "cm-mine";
          p.textContent = d.comment.time + " · " + d.comment.text;
          mine.prepend(p);
        } else {
          show(d.error || "השליחה נכשלה", false);
        }
      } catch (e) {
        show("אין חיבור לשרת. נסו שוב.", false);
      } finally {
        btn.disabled = false;
      }
    };
  });
})();
