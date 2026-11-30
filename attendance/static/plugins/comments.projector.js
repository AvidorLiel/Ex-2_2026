// Feature 2 - live comments on the projector: shown only when the lecturer turned it on.
// Anonymous names are already replaced by "אנונימי" on the server. Text via textContent only.
(function () {
  ATT_ON("lecture", ({ sid, key }) => {
    if (!sid || !key) return;
    let card = null;
    async function poll() {
      let d;
      try {
        const r = await fetch("/api/comments/" + encodeURIComponent(sid) + "/projector",
          { headers: { "X-Admin-Key": key } });
        d = await r.json();
      } catch (e) { return; }
      if (!d.on || !d.items || !d.items.length) {
        if (card) { card.remove(); card = null; }
        return;
      }
      card = ATT_CARD("commentsProjCard", "שאלות מהכיתה");
      while (card.children.length > 1) card.removeChild(card.lastChild);   // keep the <h2>
      d.items.forEach((c) => {
        const p = document.createElement("div");
        p.style.cssText = "margin:.6vw 0;font-size:1.3vw;white-space:pre-wrap";
        const who = document.createElement("b");
        who.textContent = c.name + ": ";
        const t = document.createElement("span");
        t.textContent = c.text;
        p.append(who, t);
        card.appendChild(p);
      });
    }
    poll();
    setInterval(poll, 3000);
  });
})();
