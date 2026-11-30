// After check-in: the open assignments of THIS lecture's course
// ("📝 מטלות פתוחות בקורס '<name>'"), one button per assignment that opens /homework/<id>.
// The card is rebuilt on every check-in (also when the list is empty), and an answer that belongs
// to an older check-in is ignored - so another course's list can never stay on the screen.
// textContent only.
(function () {
  let current = null;                       // sid of the latest check-in
  ATT_ON("checkin", (ci) => {
    current = ci.sid;
    const q = new URLSearchParams({ name: ci.name, device_id: ci.device_id });
    fetch(`/api/sessions/${encodeURIComponent(ci.sid)}/homework?${q}`, { cache: "no-store" })
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => {
        if (ci.sid !== current) return;                         // a newer check-in happened meanwhile
        const old = document.getElementById("homeworkOpenCard");
        if (!d || d.session_id !== ci.sid || !d.course) { if (old) old.remove(); return; }   // no course
        if (old) old.remove();
        const card = ATT_CARD("homeworkOpenCard", `📝 מטלות פתוחות בקורס '${d.course}'`);
        if (!d.assignments.length) {
          const p = document.createElement("p");
          p.className = "hint";
          p.textContent = "אין מטלות פתוחות בקורס הזה";
          card.appendChild(p);
          return;
        }
        for (const a of d.assignments) {
          const b = document.createElement("a");
          b.className = "btn big";
          b.style.display = "flex";
          b.href = `/homework/${encodeURIComponent(a.id)}`;
          b.textContent = `${a.title} · עד ${a.deadline.replace("T", " ").slice(0, 16)}`;
          card.appendChild(b);
        }
      }).catch(() => {});
  });
})();
