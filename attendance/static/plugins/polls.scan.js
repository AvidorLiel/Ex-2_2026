// Quick polls - student scan page (FR-24): after check-in, look for the lecture's active
// poll every 3 s, show big option buttons, vote once. The voted poll id is remembered in
// localStorage so a reload shows "ההצבעה נקלטה" instead of the buttons.
(function () {
  function votedKey(sid, pid) { return "att_poll_voted_" + sid + "_" + pid; }
  function wasVoted(sid, pid) {
    try { return !!localStorage.getItem(votedKey(sid, pid)); } catch (e) { return false; }
  }
  function markVoted(sid, pid) {
    try { localStorage.setItem(votedKey(sid, pid), "1"); } catch (e) {}
  }

  let timer = null;
  ATT_ON("checkin", ({ sid, name, device_id }) => {
    if (!sid || !name || !device_id) return;
    const card = ATT_CARD("pollsScan", "סקר מהיר");
    card.classList.add("hidden");
    while (card.children.length > 1) card.removeChild(card.lastChild);   // keep the <h2>
    const q = document.createElement("p");
    q.style.fontWeight = "700";
    q.style.fontSize = "1.15rem";
    const buttons = document.createElement("div");
    const msg = document.createElement("div");
    msg.className = "msg";
    card.append(q, buttons, msg);
    const base = "/api/polls/" + encodeURIComponent(sid);
    let shownId = null;

    function show(text, ok) { msg.textContent = text; msg.className = "msg " + (ok ? "ok" : "bad"); }
    function enable(on) { buttons.querySelectorAll("button").forEach((b) => { b.disabled = !on; }); }

    async function vote(pid, index) {
      enable(false);
      try {
        const r = await fetch(base + "/" + pid + "/vote", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ name, device_id, option: index }),
        });
        const d = await r.json();
        if (d.ok || d.code === "already_voted") {
          markVoted(sid, pid);
          buttons.replaceChildren();
          show(d.ok ? "ההצבעה נקלטה ✔" : d.error, true);
        } else {
          show(d.error, false);
          enable(true);
        }
      } catch (e) {
        show("אין חיבור לשרת. נסו שוב.", false);
        enable(true);
      }
    }

    async function tick() {
      try {
        const d = await (await fetch(base + "/active")).json();
        const p = d.poll;
        card.classList.toggle("hidden", !p);
        if (!p) { shownId = null; return; }
        if (p.id === shownId) return;          // already on screen - keep the student's state
        shownId = p.id;
        q.textContent = p.question;
        buttons.replaceChildren();
        msg.className = "msg";
        if (wasVoted(sid, p.id)) return show("ההצבעה נקלטה ✔", true);
        p.options.forEach((text, i) => {
          const b = document.createElement("button");
          b.className = "big secondary";
          b.style.minHeight = "48px";
          b.textContent = text;
          b.onclick = () => vote(p.id, i);
          buttons.appendChild(b);
        });
      } catch (e) { /* retry on the next tick */ }
    }
    tick();
    if (timer) clearInterval(timer);
    timer = setInterval(tick, 3000);
  });
})();
