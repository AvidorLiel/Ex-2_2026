// Plugin loader shared by lecturer.html, scan.html and projector.html.
// Each feature adds static/plugins/<feature>.<page>.js; the page calls ATT_LOAD_PLUGINS("<page>").
// Pages announce their context with ATT_EMIT("lecture" | "checkin", data); plugins listen with
// ATT_ON(name, fn) - fn runs at once if the event already happened (late-loaded scripts).
(function (global) {
  const last = {};
  const listeners = {};
  global.ATT_EMIT = function (name, data) {
    last[name] = data;
    (listeners[name] || []).forEach((fn) => { try { fn(data); } catch (e) { console.error(e); } });
  };
  global.ATT_ON = function (name, fn) {
    (listeners[name] = listeners[name] || []).push(fn);
    if (name in last) { try { fn(last[name]); } catch (e) { console.error(e); } }
  };
  // Escape user text before putting it into HTML (XSS). Prefer textContent where possible.
  global.escapeHtml = function (s) {
    return String(s ?? "").replace(/[&<>"']/g, (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  };
  // Copy text with clear feedback on the button: green "✓ הועתק!" for 2 s, or red
  // "לא הועתק – סמנו והעתיקו ידנית" + the text auto-selected (selectEl) for manual copy.
  global.ATT_COPY = function (button, text, selectEl) {
    const label = button.textContent, bg = button.style.background, fg = button.style.color;
    const done = (ok) => {
      button.textContent = ok ? "✓ הועתק!" : "לא הועתק – סמנו והעתיקו ידנית";
      button.style.background = ok ? "#14653A" : "#8A1F1F";   // success / danger text colours (>= 4.5:1 with white)
      button.style.color = "#fff";
      if (!ok && selectEl && selectEl.select) { selectEl.focus(); selectEl.select(); }
      setTimeout(() => { button.textContent = label; button.style.background = bg; button.style.color = fg; },
        ok ? 2000 : 4000);
    };
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(text).then(() => done(true), () => done(false));
    } else {
      try {
        if (selectEl && selectEl.select) selectEl.select();
        done(document.execCommand("copy"));
      } catch (e) { done(false); }
    }
  };
  // Form error in red directly UNDER the field (never one generic line under the button);
  // it disappears as soon as the user edits the field. msg "" clears it.
  global.ATT_FIELD_ERROR = function (field, msg) {
    if (!field) return;
    let p = field._errEl;
    if (!p) {
      p = document.createElement("p");
      p.className = "field-error";
      p.setAttribute("role", "alert");
      if (field.id) { p.id = field.id + "-err"; field.setAttribute("aria-describedby", p.id); }
      field.insertAdjacentElement("afterend", p);
      field._errEl = p;
      const clear = () => { p.textContent = ""; field.classList.remove("invalid"); };
      field.addEventListener("input", clear);
      field.addEventListener("change", clear);
    }
    p.textContent = msg || "";
    field.classList.toggle("invalid", !!msg);
    if (msg && field.focus) field.focus();
  };
  // After login / sign-up go back only to an INTERNAL path: "/x" - never "//host" or "/\host"
  // (browsers read both as another site = open redirect), never "https:" / "javascript:".
  global.ATT_SAFE_NEXT = function (value) {
    return /^\/(?![\/\\])[^\s]*$/.test(value || "") ? value : "/";
  };
  // 👁️ show / hide button next to a password field (login + register).
  global.ATT_PASSWORD_TOGGLE = function (input) {
    const wrap = document.createElement("span");
    wrap.className = "pw-wrap";
    input.parentNode.insertBefore(wrap, input);
    wrap.appendChild(input);
    const b = document.createElement("button");
    b.type = "button";
    b.className = "tertiary pw-eye";
    b.textContent = "👁️";
    b.setAttribute("aria-label", "הצג סיסמה");
    b.setAttribute("aria-pressed", "false");
    b.onclick = () => {
      const show = input.type === "password";
      input.type = show ? "text" : "password";
      b.setAttribute("aria-pressed", show ? "true" : "false");
      b.setAttribute("aria-label", show ? "הסתר סיסמה" : "הצג סיסמה");
    };
    wrap.appendChild(b);
    // "Caps Lock פועל" warning while typing in the password field
    const caps = document.createElement("p");
    caps.className = "form-hint caps-warn hidden";
    caps.textContent = "⇪ Caps Lock פועל";
    wrap.insertAdjacentElement("afterend", caps);
    const check = (e) => { if (e.getModifierState) caps.classList.toggle("hidden", !e.getModifierState("CapsLock")); };
    input.addEventListener("keydown", check);
    input.addEventListener("keyup", check);
    input.addEventListener("blur", () => caps.classList.add("hidden"));
  };
  // A card inside #pluginArea (or the element with id `area`) for a feature (created once).
  global.ATT_CARD = function (id, title, area) {
    let el = document.getElementById(id);
    if (!el) {
      el = document.createElement("div");
      el.id = id;
      el.className = "card";
      const h = document.createElement("h2");
      h.textContent = title;
      el.appendChild(h);
      (document.getElementById(area || "pluginArea") || document.getElementById("pluginArea") || document.body).appendChild(el);
    }
    return el;
  };
  global.ATT_LOAD_PLUGINS = function (page) {
    fetch("/api/plugins?page=" + page).then((r) => r.json()).then((d) => {
      (d.scripts || []).forEach((src) => {
        const s = document.createElement("script");
        s.src = src;
        document.body.appendChild(s);
      });
    }).catch(() => {});
  };
})(window);
