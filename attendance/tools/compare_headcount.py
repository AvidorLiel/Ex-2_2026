"""Compare the headcount methods on real class photos (for docs/headcount-results.md).

Run from attendance/:   python -m tools.compare_headcount [--photos sample_photos] [--no-yolo]

For every image in the photo folder it runs GeminiCounter, OpenCVFaceCounter and (if
ultralytics is installed) YoloCounter from core/headcount.py, measures the time of each
call, and prints a Markdown table plus mean absolute / relative error per method.

Privacy: photos are read into memory only and are never copied or uploaded anywhere
except to Gemini (same as the app). The API key is never printed (it is masked in errors).
Errors are caught per counter and per photo, so the script never crashes.
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]          # attendance/
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

from core.trust import TrustEvaluator  # noqa: E402

# Manual ground truth (counted by hand by the team), matched by file name without extension.
DEFAULT_TRUTH = {"class_p32": 45, "class_p34_flare": 46, "class_p2": 38, "class_p24": 38}
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".heic"}


# ---------------- pure helpers (unit-tested) ----------------
def abs_error(pred, true):
    """|pred - true|, or None if the counter failed (pred is None)."""
    return None if pred is None else abs(pred - true)


def rel_error(pred, true):
    """|pred - true| / true, or None if the counter failed."""
    return None if pred is None else abs(pred - true) / true


def _mean(values):
    values = [v for v in values if v is not None]
    return sum(values) / len(values) if values else None


def mean_absolute_error(preds, trues):
    """Mean of |pred - true| over the successful calls only (failed calls are skipped)."""
    return _mean(abs_error(p, t) for p, t in zip(preds, trues))


def mean_relative_error(preds, trues):
    """Mean of |pred - true| / true over the successful calls only."""
    return _mean(rel_error(p, t) for p, t in zip(preds, trues))


def true_count_for(filename, truth=DEFAULT_TRUTH):
    """Ground truth for a photo, matched by its name without folder and extension."""
    return truth.get(Path(filename).stem)


def trust_level_if_honest(true, pred):
    """Trust level the lecturer would see in an honest class: every present student
    scanned (scans = true count) and the method's number is the headcount."""
    if pred is None:
        return None
    return TrustEvaluator().evaluate(scans=true, headcount=pred).level


# ---------------- the real run ----------------
def _mask(text):
    """Error text safe for a one-line table cell: API key masked, whitespace collapsed."""
    key = os.getenv("GEMINI_API_KEY", "")
    text = " ".join(str(text).split()).replace("|", "/")
    return text.replace(key, "***") if key else text


def _build_counters(use_yolo=True):
    """Return {name: counter or error string}. Building errors are kept, not raised."""
    from core.headcount import (DEFAULT_GEMINI_MODEL, DEFAULT_GEMINI_THINKING, GeminiCounter,
                                OpenCVFaceCounter, YoloCounter)
    counters = {}
    for name, factory in (
        ("gemini", lambda: GeminiCounter(os.getenv("GEMINI_API_KEY", ""),
                                         os.getenv("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL,
                                         os.getenv("GEMINI_THINKING", DEFAULT_GEMINI_THINKING))),
        ("opencv", OpenCVFaceCounter),
        ("yolo", YoloCounter if use_yolo else None),
    ):
        if factory is None:
            counters[name] = "not run"
            continue
        try:
            counters[name] = factory()
        except ImportError:
            counters[name] = "not run (not installed)"
        except Exception as e:  # noqa: BLE001
            counters[name] = f"error: {_mask(e)[:120]}"
    return counters


def run(photo_dir, truth=DEFAULT_TRUTH, use_yolo=True):
    """Count every photo with every counter. Returns a list of row dicts."""
    counters = _build_counters(use_yolo)
    rows = []
    photos = sorted(p for p in Path(photo_dir).iterdir() if p.suffix.lower() in IMAGE_EXT)
    for photo in photos:
        data = photo.read_bytes()            # in memory only
        row = {"photo": photo.stem, "true": true_count_for(photo.name, truth)}
        for name, counter in counters.items():
            if isinstance(counter, str):     # could not be built
                row[name] = {"count": None, "seconds": None, "note": counter}
                continue
            t0 = time.perf_counter()
            try:
                n, note = counter.count(data), ""
            except Exception as e:  # noqa: BLE001 - one failure must not stop the run
                n, note = None, f"error: {_mask(e)[:120]}"
            row[name] = {"count": n, "seconds": round(time.perf_counter() - t0, 2), "note": note}
        rows.append(row)
        print(f"  done {photo.name}", file=sys.stderr)
    return rows, list(counters)


def to_markdown(rows, methods):
    def cell(r, m):
        c = r[m]
        if c["count"] is None:
            return c["note"] or "failed"
        err = abs_error(c["count"], r["true"]) if r["true"] is not None else None
        sign = "" if err is None else f" (err {c['count'] - r['true']:+d})"
        return f"{c['count']}{sign}, {c['seconds']} s"

    head = "| Photo | True | " + " | ".join(m.capitalize() for m in methods) + " |"
    lines = [head, "|" + "---|" * (2 + len(methods))]
    for r in rows:
        lines.append(f"| {r['photo']} | {r['true']} | " + " | ".join(cell(r, m) for m in methods) + " |")
    lines += ["", "| Method | MAE (people) | Mean relative error | Mean time (s) | Trust if honest class |",
              "|---|---|---|---|---|"]
    for m in methods:
        preds = [r[m]["count"] for r in rows if r["true"] is not None]
        trues = [r["true"] for r in rows if r["true"] is not None]
        mae, mre = mean_absolute_error(preds, trues), mean_relative_error(preds, trues)
        t = _mean(r[m]["seconds"] for r in rows if r[m]["count"] is not None)
        levels = ", ".join(f"{r['photo']}={trust_level_if_honest(r['true'], r[m]['count'])}"
                           for r in rows if r["true"] is not None and r[m]["count"] is not None)
        lines.append(f"| {m} | {'—' if mae is None else round(mae, 1)} | "
                     f"{'—' if mre is None else f'{mre:.1%}'} | {'—' if t is None else round(t, 2)} | "
                     f"{levels or '—'} |")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--photos", default=str(BASE / "sample_photos"))
    ap.add_argument("--no-yolo", action="store_true")
    ap.add_argument("--json", action="store_true", help="also print raw results as JSON")
    args = ap.parse_args(argv)

    from app import load_dotenv               # same tiny .env reader as the server
    load_dotenv(BASE / ".env")
    rows, methods = run(args.photos, use_yolo=not args.no_yolo)
    print(to_markdown(rows, methods))
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
