"""Feature 5 proof of concept: LLM review of homework repos (tools/homework_review_poc.py).

Not part of the web app. All HTTP (GitHub, Gemini) is faked here: no network, no key.
Privacy: the lecturer's repos.csv has student emails - only the repo URL column is used,
and repos are shown only as "Repo A/B/C" (never the URL or the GitHub owner).
"""
import json

import pytest

from tools import homework_review_poc as poc

CSV = (
    "Timestamp,Email Address,Column 3,Column 4,Repo link,Extra,Column 7\n"
    "t1,s1@ex.com,x,y,https://github.com/ownerA/ex1-repo,,\n"
    "t2,s2@ex.com,x,y,https://github.com/ownerB/Ex1.git,https://youtu.be/v,\n"
    "t3,s3@ex.com,x,y,https://www.github.com/ownerC/proj/tree/main/src,,\n"
    "t4,s4@ex.com,x,y,https://github.com/ownerA/ex1-repo/,,\n"
    "t5,s5@ex.com,x,y,not a link,,\n"
    "t6,s6@ex.com,x,y,https://github.com/ownerD/d,https://github.com/ownerD/d,\n"
)


@pytest.fixture
def csv_path(tmp_path):
    p = tmp_path / "repos.csv"
    p.write_text(CSV, encoding="utf-8")
    return p


# ---------------- reading repos.csv ----------------
def test_repo_urls_uses_only_the_github_column_normalized_and_unique(csv_path):
    urls = poc.repo_urls(csv_path)
    assert urls == ["https://github.com/ownerA/ex1-repo", "https://github.com/ownerB/Ex1",
                    "https://github.com/ownerC/proj", "https://github.com/ownerD/d"]
    assert not any("@" in u for u in urls)


@pytest.mark.parametrize("url, expected", [
    ("https://github.com/a/b", ("a", "b")),
    ("http://www.github.com/a/b.git", ("a", "b")),
    ("https://github.com/a/b/tree/main/src?x=1#y", ("a", "b")),
    ("github.com/a/b/", ("a", "b")),
    ("https://gitlab.com/a/b", None),
    ("https://github.com/a", None),
])
def test_parse_repo(url, expected):
    assert poc.parse_repo(url) == expected


# ---------------- choosing files ----------------
TREE = [
    {"path": "README.md", "type": "blob", "size": 900},
    {"path": "src/Main.java", "type": "blob", "size": 3000},
    {"path": "src/Shape.java", "type": "blob", "size": 1200},
    {"path": "src/Big.java", "type": "blob", "size": 90000},          # too big
    {"path": "tests/test_shape.py", "type": "blob", "size": 500},
    {"path": "node_modules/lib/x.js", "type": "blob", "size": 100},  # vendored
    {"path": "logo.png", "type": "blob", "size": 400},               # not source
    {"path": "a.py", "type": "blob", "size": 10}, {"path": "b.py", "type": "blob", "size": 10},
    {"path": "c.py", "type": "blob", "size": 10},
    {"path": "src", "type": "tree"},
]


def test_select_files_readme_plus_up_to_5_small_source_files():
    readme, sources = poc.select_files(TREE)
    assert readme == "README.md"
    assert len(sources) == poc.MAX_SOURCE_FILES == 5
    assert "src/Big.java" not in sources and "logo.png" not in sources
    assert not any(s.startswith("node_modules/") for s in sources)
    assert "tests/test_shape.py" in sources        # tests are part of the rubric


def test_select_files_without_readme():
    readme, sources = poc.select_files([{"path": "x.py", "type": "blob", "size": 5}])
    assert readme is None and sources == ["x.py"]


# ---------------- fetching from GitHub (faked) ----------------
class FakeResp:
    def __init__(self, status=200, data=None, text=""):
        self.status_code, self._data, self.text = status, data, text

    def json(self):
        return self._data


def fake_github(repos):
    """repos: {(owner, repo): {"private": bool, "files": {path: text}}}; missing -> 404."""
    calls = []

    def get(url, headers=None, timeout=None):
        calls.append(url)
        for (o, r), info in repos.items():
            if url == f"https://api.github.com/repos/{o}/{r}":
                return FakeResp(data={"private": info["private"], "default_branch": "main"})
            if url == f"https://api.github.com/repos/{o}/{r}/git/trees/main?recursive=1":
                return FakeResp(data={"tree": [{"path": p, "type": "blob", "size": len(t)}
                                               for p, t in info["files"].items()]})
            prefix = f"https://raw.githubusercontent.com/{o}/{r}/main/"
            if url.startswith(prefix):
                return FakeResp(text=info["files"][url[len(prefix):]])
        return FakeResp(status=404, data={"message": "Not Found"})
    get.calls = calls
    return get


def test_fetch_repo_reads_readme_and_sources():
    get = fake_github({("o", "r"): {"private": False, "files": {"README.md": "# Hi", "m.py": "print(1)"}}})
    c = poc.fetch_repo("o", "r", get=get)
    assert c.readme == "# Hi" and c.files == {"m.py": "print(1)"}


def test_fetch_repo_returns_none_for_missing_or_private():
    get = fake_github({("o", "p"): {"private": True, "files": {"a.py": "x"}}})
    assert poc.fetch_repo("o", "p", get=get) is None
    assert poc.fetch_repo("o", "missing", get=get) is None


def test_long_files_are_truncated():
    get = fake_github({("o", "r"): {"private": False, "files": {"m.py": "x" * 9000}}})
    c = poc.fetch_repo("o", "r", get=get)
    assert len(c.files["m.py"]) <= poc.MAX_FILE_CHARS + 40 and "[truncated]" in c.files["m.py"]


def test_pick_repos_skips_unavailable_and_stops_at_n():
    get = fake_github({
        ("a", "1"): {"private": False, "files": {"a.py": "1"}},
        ("b", "2"): {"private": True, "files": {"a.py": "2"}},
        ("c", "3"): {"private": False, "files": {"a.py": "3"}},
        ("d", "4"): {"private": False, "files": {"a.py": "4"}},
        ("e", "5"): {"private": False, "files": {"a.py": "5"}},
    })
    urls = [f"https://github.com/{o}/{r}" for o, r in [("a", "1"), ("b", "2"), ("x", "9"), ("c", "3"),
                                                        ("d", "4"), ("e", "5")]]
    picked = poc.pick_repos(urls, n=3, get=get)
    assert [p.label for p in picked] == ["Repo A", "Repo B", "Repo C"]
    assert [p.files["a.py"] for p in picked] == ["1", "3", "4"]
    assert not any("github.com/e/5" in u for u in get.calls)      # stopped after 3


# ---------------- prompts ----------------
def test_review_prompt_has_rubric_and_code_but_no_owner():
    c = poc.RepoContent(label="Repo B", owner="ownerB", repo="ex1", readme="# R",
                        files={"src/A.java": "class A {}"}, fetch_seconds=0.1)
    p = poc.build_review_prompt(c)
    for word in ("correctness", "design/OOP", "clarity", "tests", "suggestions", "0-100", "Repo B"):
        assert word in p, word
    assert "class A {}" in p and "src/A.java" in p
    assert "ownerB" not in p and "github.com" not in p


def test_comparison_prompt_uses_the_reviews():
    p = poc.build_comparison_prompt([{"repo": "Repo A", "summary": "good"}, {"repo": "Repo B", "summary": "ok"}])
    assert "Repo A" in p and "Repo B" in p and "common_strengths" in p and "recurring_mistakes" in p


# ---------------- Gemini call (faked) ----------------
def test_call_gemini_sends_settings_and_parses_json(monkeypatch):
    sent = {}

    def post(url, params=None, json=None, timeout=None):
        sent.update(url=url, body=json, timeout=timeout)
        return FakeResp(data={"candidates": [{"content": {"parts": [{"text": '{"a": 1}'}]}}]})
    out = poc.call_gemini("hi", key="k", model="m-1", thinking="high", post=post)
    assert out == {"a": 1}
    assert "models/m-1:generateContent" in sent["url"] and sent["timeout"] == poc.GEMINI_TIMEOUT
    cfg = sent["body"]["generationConfig"]
    assert cfg["responseMimeType"] == "application/json"
    assert cfg["thinkingConfig"] == {"thinkingLevel": "high"}


def test_call_gemini_error_never_shows_the_key():
    def post(url, params=None, json=None, timeout=None):
        return FakeResp(status=400, text="bad request for key SECRETKEY123")
    with pytest.raises(RuntimeError) as e:
        poc.call_gemini("hi", key="SECRETKEY123", model="m", thinking="high", post=post)
    assert "SECRETKEY123" not in str(e.value) and "400" in str(e.value)


@pytest.mark.parametrize("raw, expected", [(85, 85), ("90", 90), (150, 100), (-3, 0), ("n/a", None)])
def test_grade_is_clamped(raw, expected):
    assert poc.clamp_grade(raw) == expected


# ---------------- end to end (all faked) ----------------
def test_run_reviews_each_repo_then_compares_and_report_is_anonymous(csv_path):
    get = fake_github({(o, r): {"private": False, "files": {"README.md": f"# {o}", "m.py": "x = 1"}}
                       for o, r in [("ownerA", "ex1-repo"), ("ownerB", "Ex1"), ("ownerC", "proj")]})
    prompts = []

    def gemini(prompt):
        prompts.append(prompt)
        if "common_strengths" in prompt:
            return {"common_strengths": ["s"], "recurring_mistakes": ["m"], "notes": "n"}
        label = "Repo " + prompt.split("Repo ")[1][0]
        return {"repo": label, "correctness": "c", "design_oop": "d", "clarity": "cl", "tests": "t",
                "suggestions": ["x"], "summary": "sum", "suggested_grade": "77"}
    result = poc.run(csv_path, n=3, get=get, gemini=gemini)
    assert [r["repo"] for r in result["reviews"]] == ["Repo A", "Repo B", "Repo C"]
    assert all(r["suggested_grade"] == 77 for r in result["reviews"])
    assert all(r["fetch_seconds"] >= 0 and r["review_seconds"] >= 0 for r in result["reviews"])
    assert result["comparison"]["recurring_mistakes"] == ["m"]
    assert len(prompts) == 4                       # 3 reviews + 1 comparison
    md = poc.to_markdown(result)
    assert "Repo A" in md and "77" in md
    for secret in ("ownerA", "ownerB", "ownerC", "github.com", "@"):
        assert secret not in md and secret not in json.dumps(result, ensure_ascii=False), secret
