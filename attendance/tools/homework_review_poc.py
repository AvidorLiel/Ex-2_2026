"""Feature 5 proof of concept: LLM review of homework repositories (NOT part of the web app).

Reads the lecturer's list of Ex1 repos (repos.csv, git-ignored - it has student emails),
picks the first N public GitHub repos, fetches each README + up to 5 small source files,
asks Gemini (our existing settings: GEMINI_MODEL / GEMINI_THINKING) for a rubric review
with an UNOFFICIAL suggested grade, then asks for a comparison across the repos.

Privacy: only the column with GitHub links is read (never the email column). Repos are
reported only as "Repo A/B/C"; URLs and GitHub owners are never printed or sent to Gemini.

Usage (from attendance/):
    python -m tools.homework_review_poc [--csv sample_homework/repos.csv] [--n 3] [--json out.json]
Design: docs/feature5-homework-poc.md (designed feature: SRS FR-29..FR-31).
"""
import argparse
import csv
import json
import os
import re
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import requests

BASE = Path(__file__).resolve().parents[1]
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
GEMINI_TIMEOUT = 120
GITHUB_API = "https://api.github.com/repos/{owner}/{repo}"
RAW = "https://raw.githubusercontent.com/{owner}/{repo}/{branch}/{path}"

MAX_SOURCE_FILES = 5
MAX_FILE_BYTES = 20_000          # skip bigger files (keeps the prompt small)
MAX_FILE_CHARS = 6_000           # truncate a chosen file after this many characters
SOURCE_EXT = (".py", ".java", ".js", ".ts", ".jsx", ".tsx", ".c", ".cpp", ".h", ".hpp",
              ".cs", ".kt", ".go", ".rb", ".php", ".html", ".css")
SKIP_DIRS = ("node_modules/", "venv/", ".venv/", "dist/", "build/", "target/", ".git/",
             "__pycache__/", "vendor/")

RUBRIC = ("correctness (does the code do what the README / assignment says, obvious bugs)",
          "design/OOP (classes, responsibilities, coupling, patterns, KISS)",
          "clarity (naming, structure, README, comments)",
          "tests (are there tests, what do they cover)",
          "suggestions (2-4 concrete improvements)")


@dataclass
class RepoContent:
    label: str
    owner: str = field(repr=False)
    repo: str = field(repr=False)
    readme: Optional[str]
    files: dict
    fetch_seconds: float


# ---------------- reading repos.csv ----------------
def parse_repo(url: str):
    """'https://github.com/owner/repo(.git)(/tree/...)' -> (owner, repo); anything else -> None."""
    m = re.match(r"^(?:https?://)?(?:www\.)?github\.com/([\w.-]+)/([\w.-]+)", (url or "").strip())
    if not m:
        return None
    owner, repo = m.group(1), re.sub(r"\.git$", "", m.group(2))
    return (owner, repo) if repo else None


def repo_urls(csv_path) -> list:
    """Unique normalized repo URLs from the column where most cells are GitHub links.
    The column is found by its content, so the email column is never read by name."""
    with open(csv_path, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))[1:]
    width = max((len(r) for r in rows), default=0)
    counts = [sum("github.com" in (r[i] if i < len(r) else "") for r in rows) for i in range(width)]
    if not counts or max(counts) == 0:
        return []
    col = counts.index(max(counts))
    out = []
    for r in rows:
        parsed = parse_repo(r[col] if col < len(r) else "")
        if parsed:
            url = "https://github.com/{}/{}".format(*parsed)
            if url not in out:
                out.append(url)
    return out


# ---------------- choosing and fetching files ----------------
def select_files(tree, max_files=MAX_SOURCE_FILES):
    """Root README + up to max_files small source files (shallow paths first)."""
    blobs = [t for t in tree if t.get("type") == "blob"]
    readme = next((t["path"] for t in blobs if t["path"].lower() in ("readme.md", "readme.txt", "readme")), None)
    sources = [t for t in blobs
               if t["path"].lower().endswith(SOURCE_EXT) and t.get("size", 0) <= MAX_FILE_BYTES
               and not any(t["path"].startswith(d) or f"/{d}" in t["path"] for d in SKIP_DIRS)]
    sources.sort(key=lambda t: (t["path"].count("/"), t["path"]))
    # "tests" is in the rubric, so one test file (if any) is always included.
    tests = [t for t in sources if "test" in t["path"].lower()]
    chosen = tests[:1] + [t for t in sources if t not in tests[:1]][:max_files - len(tests[:1])]
    return readme, sorted(t["path"] for t in chosen)


def _truncate(text: str) -> str:
    return text if len(text) <= MAX_FILE_CHARS else text[:MAX_FILE_CHARS] + "\n... [truncated]"


def fetch_repo(owner, repo, get=requests.get, label="", token=None, max_files=MAX_SOURCE_FILES):
    """README + chosen source files of a PUBLIC repo, or None (missing / private / error)."""
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "homework-review-poc"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    t0 = time.perf_counter()
    try:
        meta = get(GITHUB_API.format(owner=owner, repo=repo), headers=headers, timeout=20)
        if meta.status_code != 200 or meta.json().get("private"):
            return None
        branch = meta.json().get("default_branch") or "main"
        tree = get(GITHUB_API.format(owner=owner, repo=repo) + f"/git/trees/{branch}?recursive=1",
                   headers=headers, timeout=20)
        if tree.status_code != 200:
            return None
        readme_path, sources = select_files(tree.json().get("tree", []), max_files)

        def raw(path):
            r = get(RAW.format(owner=owner, repo=repo, branch=branch, path=path), timeout=20)
            return _truncate(r.text) if r.status_code == 200 else None
        readme = raw(readme_path) if readme_path else None
        files = {p: t for p in sources if (t := raw(p)) is not None}
    except requests.RequestException:
        return None
    if not readme and not files:
        return None
    return RepoContent(label, owner, repo, readme, files, round(time.perf_counter() - t0, 2))


def pick_repos(urls, n=3, get=requests.get, token=None):
    """First n repos (file order) that are public and readable, labelled Repo A, B, C..."""
    picked = []
    for url in urls:
        if len(picked) == n:
            break
        parsed = parse_repo(url)
        if not parsed:
            continue
        c = fetch_repo(*parsed, get=get, label=f"Repo {chr(ord('A') + len(picked))}", token=token)
        if c:
            picked.append(c)
    return picked


# ---------------- prompts ----------------
def build_review_prompt(c: RepoContent) -> str:
    """Rubric prompt for one repo. Contains the code, never the URL or the GitHub owner."""
    parts = [
        f"You review {c.label}, a student's homework repository (course: Introduction to Software "
        "Engineering, exercise 1). Review it with this rubric:",
        *[f"- {r}" for r in RUBRIC],
        "Give an UNOFFICIAL suggested grade 0-100 (a hint for the lecturer, not a final grade).",
        "Only judge what is in the files below; if something cannot be judged from them, say so. "
        "Do not mention any person's name.",
        'Answer ONLY with JSON: {"repo": "<label>", "correctness": "...", "design_oop": "...", '
        '"clarity": "...", "tests": "...", "suggestions": ["..."], "summary": "<2 sentences>", '
        '"suggested_grade": <0-100>}',
        "", "=== README ===", c.readme or "(no README)",
    ]
    for path, text in c.files.items():
        parts += ["", f"=== FILE {path} ===", text]
    return "\n".join(parts)


def build_comparison_prompt(reviews) -> str:
    return ("Here are reviews of several student repositories for the same exercise. Compare them for "
            "the lecturer. Do not mention any person's name. Answer ONLY with JSON: "
            '{"common_strengths": ["..."], "recurring_mistakes": ["..."], "notes": "<2-3 sentences, '
            'e.g. which repo is strongest and why>"}\n\n'
            + json.dumps(reviews, ensure_ascii=False, indent=1))


# ---------------- Gemini ----------------
def call_gemini(prompt, key, model, thinking, post=requests.post) -> dict:
    """One generateContent call in JSON mode. Errors never include the API key."""
    cfg = {"responseMimeType": "application/json"}
    if thinking and thinking.lower() != "default":
        cfg["thinkingConfig"] = {"thinkingLevel": thinking.lower()}
    body = {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": cfg}
    r = post(GEMINI_URL.format(model=model), params={"key": key}, json=body, timeout=GEMINI_TIMEOUT)
    if r.status_code != 200:
        raise RuntimeError(f"Gemini error {r.status_code}: {(r.text or '')[:200].replace(key, '***')}")
    text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
    return json.loads(text)


def clamp_grade(raw):
    try:
        return max(0, min(100, int(float(raw))))
    except (TypeError, ValueError):
        return None


# ---------------- the run ----------------
def run(csv_path, n=3, get=requests.get, gemini=None, token=None) -> dict:
    """Review each picked repo (one Gemini call each, timed), then one comparison call.
    The result holds only labels (Repo A/B/C) - no URLs, no owners."""
    repos = pick_repos(repo_urls(csv_path), n=n, get=get, token=token)
    reviews = []
    for c in repos:
        t0 = time.perf_counter()
        rv = gemini(build_review_prompt(c))
        rv["repo"] = c.label
        rv["suggested_grade"] = clamp_grade(rv.get("suggested_grade"))
        rv["files_reviewed"] = len(c.files) + (1 if c.readme else 0)
        rv["fetch_seconds"] = c.fetch_seconds
        rv["review_seconds"] = round(time.perf_counter() - t0, 1)
        reviews.append(rv)
    t0 = time.perf_counter()
    comparison = gemini(build_comparison_prompt(reviews)) if reviews else {}
    return {"reviews": reviews, "comparison": comparison,
            "comparison_seconds": round(time.perf_counter() - t0, 1)}


def to_markdown(result) -> str:
    lines = ["| Repo | Files | Fetch (s) | Review (s) | Suggested grade (unofficial) |", "|---|---|---|---|---|"]
    for r in result["reviews"]:
        lines.append(f"| {r['repo']} | {r['files_reviewed']} | {r['fetch_seconds']} | {r['review_seconds']} | "
                     f"{r['suggested_grade']} |")
    for r in result["reviews"]:
        lines += ["", f"### {r['repo']}", f"- **Summary:** {r.get('summary', '')}",
                  f"- **Correctness:** {r.get('correctness', '')}", f"- **Design/OOP:** {r.get('design_oop', '')}",
                  f"- **Clarity:** {r.get('clarity', '')}", f"- **Tests:** {r.get('tests', '')}",
                  "- **Suggestions:** " + "; ".join(r.get("suggestions") or [])]
    cmp_ = result.get("comparison") or {}
    lines += ["", f"### Comparison ({result.get('comparison_seconds', 0)} s)",
              "- **Common strengths:** " + "; ".join(cmp_.get("common_strengths") or []),
              "- **Recurring mistakes:** " + "; ".join(cmp_.get("recurring_mistakes") or []),
              f"- **Notes:** {cmp_.get('notes', '')}"]
    return "\n".join(lines)


def main(argv=None):
    sys.path.insert(0, str(BASE))
    from app import load_dotenv
    from core.headcount import DEFAULT_GEMINI_MODEL, DEFAULT_GEMINI_THINKING
    load_dotenv(BASE / ".env")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--csv", default=str(BASE / "sample_homework" / "repos.csv"))
    ap.add_argument("--n", type=int, default=3)
    ap.add_argument("--json", help="also save the anonymized result as JSON here")
    a = ap.parse_args(argv)
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        sys.exit("GEMINI_API_KEY is not set in attendance/.env")
    model = os.getenv("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL
    thinking = os.getenv("GEMINI_THINKING", DEFAULT_GEMINI_THINKING)
    result = run(a.csv, n=a.n, token=os.getenv("GITHUB_TOKEN"),
                 gemini=lambda p: call_gemini(p, key, model, thinking))
    result["model"], result["thinking"] = model, thinking
    if a.json:
        Path(a.json).write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"model={model} thinking={thinking}\n")
    print(to_markdown(result))


if __name__ == "__main__":
    main()
