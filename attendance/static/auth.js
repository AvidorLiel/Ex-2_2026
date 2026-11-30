// One navigation bar for every page with a header (feature/accounts):
// - the app name is a link to "/" (the server sends each role to its home page),
// - links by role (lecturer / student / not logged in), the current page is marked,
// - the logged-in user's name + "התנתקות" (for students too),
// - on a phone the links fold into a ☰ menu.
// window.ATT_ME is a promise of the user ({full_name, role, ...}) or null (not logged in).
(function (global) {
  global.ATT_ME = fetch("/api/me").then((r) => r.json()).then((d) => d.user).catch(() => null);

  function lectureLinks() {
    // the open lecture is kept in this browser (lecturer page) - its online sheet needs the admin key
    let S = null;
    try { S = JSON.parse(localStorage.getItem("att_lecture")); } catch (e) { S = null; }
    return S && S.sid ? `/sheet#sid=${S.sid}&key=${encodeURIComponent(S.key)}` : "";
  }

  function links(u) {
    // "🏠 דף הבית" is always the FIRST item (also first in the ☰ menu on a phone):
    // lecturer -> the courses page, student -> the student home, not logged in -> "/" (login).
    const home = u && u.role === "lecturer" ? "/lecturer#tab=course" : "/";
    if (u && u.role === "lecturer") {
      const sheet = lectureLinks();
      return [["🏠 דף הבית", home], ["הקורסים שלי", "/lecturer#tab=course"], ["ההרצאה הנוכחית", "/lecturer#tab=lecture"],
              ...(sheet ? [["גיליון נוכחות", sheet]] : []), ["מטלות", "/lecturer#tab=homework"],
              ["דוחות", "/lecturer#tab=course"]];
    }
    if (u) return [["🏠 דף הבית", home], ["הקורסים שלי", "/"], ["סריקת נוכחות", "/scan"], ["מטלות", "/#assignments"]];
    return [["🏠 דף הבית", home], ["סריקת נוכחות", "/scan"]];
  }

  function isCurrent(href) {
    const [path, hash] = href.split("#");
    const here = location.pathname === "/course" ? "/lecturer" : location.pathname;
    if (path !== here) return false;
    if (path === "/lecturer") {
      const tab = new URLSearchParams(location.hash.slice(1)).get("tab") ||
        (() => { try { return JSON.parse(localStorage.getItem("att_tab")); } catch (e) { return null; } })() || "lecture";
      return (hash || "").replace("tab=", "") === tab;
    }
    return !hash;
  }

  function render(u) {
    const inner = document.querySelector(".app-header .inner");
    if (!inner || document.getElementById("appNav")) return;
    // the app name -> home page by role
    const old = inner.querySelector(".brand");
    const brand = document.createElement("a");
    brand.className = "brand";
    brand.href = "/";
    brand.textContent = "נוכחות חכמה";
    if (old) old.replaceWith(brand); else inner.prepend(brand);

    const toggle = document.createElement("button");
    toggle.type = "button";
    toggle.className = "nav-toggle secondary";
    toggle.textContent = "☰";
    toggle.setAttribute("aria-label", "תפריט");
    toggle.setAttribute("aria-expanded", "false");
    toggle.setAttribute("aria-controls", "appNav");

    const nav = document.createElement("nav");
    nav.id = "appNav";
    nav.className = "app-nav";
    nav.setAttribute("aria-label", "ניווט ראשי");
    const mark = () => nav.querySelectorAll("a[data-nav]").forEach((a) => {
      if (isCurrent(a.getAttribute("href"))) a.setAttribute("aria-current", "page");
      else a.removeAttribute("aria-current");
    });
    for (const [text, href] of links(u)) {
      const a = document.createElement("a");
      a.textContent = text;
      a.href = href;
      a.dataset.nav = "1";
      nav.appendChild(a);
    }
    const who = document.createElement("span");
    who.className = "nav-user";
    if (u) {
      who.textContent = `👤 ${u.full_name}` + (u.role === "lecturer" ? " (מרצה)" : "");
      const out = document.createElement("button");
      out.type = "button"; out.className = "secondary"; out.textContent = "התנתקות";
      out.onclick = () => fetch("/api/auth/logout", { method: "POST" }).then(() => { location.href = "/login"; });
      nav.append(who, out);
    } else if (!["/login", "/register"].includes(location.pathname)) {
      const a = document.createElement("a");
      a.className = "btn secondary";
      a.href = "/login?next=" + encodeURIComponent(location.pathname + location.search);
      a.textContent = "התחברות";
      nav.appendChild(a);
    }
    toggle.onclick = () => {
      const open = nav.classList.toggle("open");
      toggle.setAttribute("aria-expanded", open ? "true" : "false");
    };
    inner.append(toggle, nav);
    mark();
    global.addEventListener("hashchange", mark);
  }

  global.ATT_ME.then((u) => {
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => render(u));
    else render(u);
  });
})(window);
