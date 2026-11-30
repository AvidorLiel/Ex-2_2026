// Quick polls - projector page (FR-25): the active poll's question + live result bars.
// Hidden while no poll is open. User text only via textContent.
(function () {
  const STYLE = `
#pollsProj { background: #fff; color: var(--text-body); text-align: right; direction: rtl; font-size: 1.4vw; }
#pollsProj h2 { color: var(--text); }
#pollsProj .pq { font-weight: 700; font-size: 1.8vw; margin-bottom: .6vw; }
#pollsProj .pl { display: flex; justify-content: space-between; gap: 1vw; margin-top: .6vw; }
#pollsProj .pt { height: 1.2vw; min-height: 10px; background: var(--sky-tint); border-radius: .6vw; overflow: hidden; }
#pollsProj .pf { height: 100%; background: var(--primary); transition: width .5s; }
`;
  let timer = null;
  ATT_ON("lecture", ({ sid, key }) => {
    if (!sid || !key) return;
    if (!document.getElementById("pollsProjStyle")) {
      const st = document.createElement("style");
      st.id = "pollsProjStyle";
      st.textContent = STYLE;
      document.head.appendChild(st);
    }
    const card = ATT_CARD("pollsProj", "סקר");
    card.classList.add("hidden");
    while (card.children.length > 1) card.removeChild(card.lastChild);   // keep the <h2>
    const body = document.createElement("div");
    card.appendChild(body);
    const url = "/api/polls/" + encodeURIComponent(sid) + "/results";

    async function tick() {
      try {
        const r = await fetch(url, { headers: { "X-Admin-Key": key } });
        if (!r.ok) return;
        const d = await r.json();
        const p = (d.polls || []).find((x) => x.active);
        card.classList.toggle("hidden", !p);
        body.replaceChildren();
        if (!p) return;
        const q = document.createElement("div");
        q.className = "pq";
        q.textContent = p.question;
        body.appendChild(q);
        p.options.forEach((o) => {
          const l = document.createElement("div");
          l.className = "pl";
          const a = document.createElement("span");
          a.textContent = o.text;
          const b = document.createElement("span");
          b.textContent = o.votes + " (" + o.percent + "%)";
          l.append(a, b);
          const t = document.createElement("div");
          t.className = "pt";
          const f = document.createElement("div");
          f.className = "pf";
          f.style.width = o.percent + "%";
          t.appendChild(f);
          body.append(l, t);
        });
        const tot = document.createElement("div");
        tot.className = "pl";
        tot.textContent = "סה\"כ: " + p.total;
        body.appendChild(tot);
      } catch (e) { /* retry on the next tick */ }
    }
    tick();
    if (timer) clearInterval(timer);
    timer = setInterval(tick, 2000);
  });
})();
