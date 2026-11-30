// After check-in: the open assignments of this lecture's course ("מטלות פתוחות בקורס"),
// one button per assignment that opens /homework/<id>. textContent only.
ATT_ON("checkin", (ci) => {
  const q = new URLSearchParams({ name: ci.name, device_id: ci.device_id });
  fetch(`/api/sessions/${ci.sid}/homework?${q}`).then((r) => (r.ok ? r.json() : { assignments: [] }))
    .then((d) => {
      if (!d.assignments || !d.assignments.length) return;
      const card = ATT_CARD("homeworkOpenCard", "📝 מטלות פתוחות בקורס");
      while (card.children.length > 1) card.removeChild(card.lastChild);
      for (const a of d.assignments) {
        const b = document.createElement("a");
        b.className = "btn big";
        b.style.display = "block";
        b.style.margin = "8px 0";
        b.style.textAlign = "center";
        b.href = `/homework/${encodeURIComponent(a.id)}`;
        b.textContent = `${a.title} · עד ${a.deadline.replace("T", " ").slice(0, 16)}`;
        card.appendChild(b);
      }
    }).catch(() => {});
});
