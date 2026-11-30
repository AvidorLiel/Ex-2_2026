// Name search rules for the student's name picker (scan.html).
// Same algorithm as core/name_search.py (unit-tested in Python; a test checks that the
// constants below are identical in both files). The server stays the source of truth:
// /api/attend checks the exact roster name.
(function (global) {
  const REMOVE_CHARS = ",.'\"׳״";
  const HYPHEN = "-";
  const MAX_RESULTS = 8;

  // lower-case, remove , . ' " ׳ ״ ; hyphen -> space; collapse spaces; trim
  function normalizeName(text) {
    let s = String(text || "").toLowerCase();
    s = Array.from(s).filter((ch) => !REMOVE_CHARS.includes(ch)).join("");
    s = s.split(HYPHEN).join(" ");
    return s.replace(/\s+/g, " ").trim();
  }

  // Every query word must appear somewhere in the name (spaces ignored).
  // Returns { names: [...up to MAX_RESULTS], more: true if there were more matches }.
  function matchNames(roster, query, limit) {
    limit = limit || MAX_RESULTS;
    const words = normalizeName(query).split(" ").filter(Boolean);
    if (!words.length) return { names: [], more: false };
    const found = roster.filter((n) => {
      const compact = normalizeName(n).split(" ").join("");
      return words.every((w) => compact.includes(w));
    });
    return { names: found.slice(0, limit), more: found.length > limit };
  }

  global.NameMatch = { normalizeName, matchNames, MAX_RESULTS };
})(window);
