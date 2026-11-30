// Shared by the pages with a header: who is logged in + "התנתקות" (feature/accounts).
// window.ATT_ME is a promise of the user ({full_name, role, ...}) or null (not logged in).
(function (global) {
  global.ATT_ME = fetch("/api/me").then((r) => r.json()).then((d) => d.user).catch(() => null);
  function render(u) {
    const inner = document.querySelector(".app-header .inner");
    if (!inner || document.getElementById("authBox")) return;
    const box = document.createElement("span");
    box.id = "authBox";
    box.className = "row";
    box.style.marginInlineStart = "auto";
    box.style.gap = "8px";
    if (u) {
      const hi = document.createElement("span");
      hi.textContent = `שלום, ${u.full_name}` + (u.role === "lecturer" ? " (מרצה)" : "");
      const out = document.createElement("button");
      out.type = "button"; out.className = "secondary"; out.textContent = "התנתקות";
      out.onclick = () => fetch("/api/auth/logout", { method: "POST" }).then(() => { location.href = "/login"; });
      box.append(hi, out);
    } else {
      const a = document.createElement("a");
      a.className = "btn secondary"; a.href = "/login?next=" + encodeURIComponent(location.pathname + location.search);
      a.textContent = "התחברות";
      box.appendChild(a);
    }
    inner.appendChild(box);
  }
  global.ATT_ME.then((u) => {
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => render(u));
    else render(u);
  });
})(window);
