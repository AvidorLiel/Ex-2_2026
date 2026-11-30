# Headcount evaluation on real class photos

**Purpose:** decide which headcount method (`core/headcount.py`) the demo uses by default and which one is the fallback, using real photos of our class. Feeds the tools report ([`tools-report.md`](tools-report.md)) and requirement FR-10 / NFR-12 in the [SRS](SRS.md).

**Date:** 2026-11-29. **Machine:** the lecturer laptop (Windows, CPU only). **Tool:** `attendance/tools/compare_headcount.py` (run from `attendance/`: `python -m tools.compare_headcount`). It calls the same `GeminiCounter`, `OpenCVFaceCounter` and `YoloCounter` classes as the app and measures the time of each call. Every number below was printed by this script; nothing is estimated.

**Privacy:** the 4 photos are real photos of our class. They stay in `attendance/sample_photos/`, which is git-ignored, and are **not** in the repository. They were read into memory only. Gemini received each photo (downsized JPEG) with a prompt that asks for a number only.

## 1. Photos and ground truth

The true counts were counted by hand by the team.

| Photo | True count | Notes |
|---|---|---|
| class_p32 | 45 | Same lecture as class_p34_flare, no flare |
| class_p34_flare | 46 | Same lecture and day as class_p32; strong projector light flare |
| class_p2 | 38 | Another day |
| class_p24 | 38 | Another day |

## 2. Methods

| Method | What it is | Setup used |
|---|---|---|
| Gemini | Vision LLM through the Gemini REST API | `gemini-3.5-flash` (main run); `gemini-flash-lite-latest` (comparison run). 60 s timeout. Needs internet + API key |
| OpenCV | Haar cascade frontal-face detection | `opencv-python` 4.14.0, offline |
| YOLO | YOLOv8n person detector (`ultralytics` 8.4.221) | Offline after a one-time ~6 MB model download. Install took 229 s |

**Finding before the measurements:** the code's original default model `gemini-2.5-flash` now fails with HTTP 404 ("This model models/gemini-2.5-flash is no longer available") for every photo. A run with the alias `gemini-flash-latest` also failed on all 4 photos (2× read timeout at 60 s, 2× HTTP 503 "high demand"). The default was changed to `gemini-3.5-flash` (`DEFAULT_GEMINI_MODEL` in `core/headcount.py`, test `test_robustness.py::test_default_gemini_model_is_the_working_one`).

## 3. Results

### 3.1 Main run (defaults: `gemini-3.5-flash`, OpenCV, YOLO)

Cell = count (error vs. true), time per call.

| Photo | True | Gemini 3.5 Flash | OpenCV | YOLO |
|---|---|---|---|---|
| class_p2 | 38 | 37 (−1), 29.79 s | 11 (−27), 0.96 s | 13 (−25), 2.15 s |
| class_p24 | 38 | failed: read timeout (60 s) | 11 (−27), 0.95 s | 13 (−25), 0.08 s |
| class_p32 | 45 | 43 (−2), 57.21 s | 15 (−30), 0.91 s | 13 (−32), 0.07 s |
| class_p34_flare | 46 | failed: read timeout (60 s) | 13 (−33), 0.91 s | 14 (−32), 0.08 s |

| Method | Mean absolute error (people) | Mean relative error | Mean time per photo | Successful calls |
|---|---|---|---|---|
| Gemini 3.5 Flash | 1.5 | 3.5% | 43.5 s | 2 / 4 |
| OpenCV | 29.2 | 70.1% | 0.93 s | 4 / 4 |
| YOLO | 28.5 | 68.1% | 0.59 s (first call 2.15 s, then 0.07–0.08 s) | 4 / 4 |

Means are over successful calls only.

### 3.2 Earlier Gemini 3.5 Flash run (same day, same photos)

| Photo | True | Gemini 3.5 Flash |
|---|---|---|
| class_p2 | 38 | 37 (−1), 24.15 s |
| class_p24 | 38 | failed: HTTP 503 "This model is currently experiencing high demand" |
| class_p32 | 45 | 45 (0), 9.39 s |
| class_p34_flare | 46 | 45 (−1), 43.04 s |

Mean absolute error 0.7 people, mean relative error 1.6%, mean time 25.53 s, 3 / 4 successful. A single extra call on class_p32 in a model probe returned **52** (+7) in 45.8 s, so the answer for the same photo is not always the same.

### 3.3 Comparison: `gemini-flash-lite-latest` (fast model)

| Photo | True | Gemini Flash Lite |
|---|---|---|
| class_p2 | 38 | 37 (−1), 1.83 s |
| class_p24 | 38 | 53 (+15), 1.59 s |
| class_p32 | 45 | 68 (+23), 1.46 s |
| class_p34_flare | 46 | 55 (+9), 1.98 s |

Mean absolute error 12.0 people, mean relative error 28.2%, mean time 1.71 s, 4 / 4 successful. It is fast and reliable but overcounts badly.

### 3.4 Real endpoint test (server + `POST /api/sessions/<id>/headcount`, photo class_p32)

| Try | Result |
|---|---|
| 1 | HTTP 200 `{"headcount": 13, "method": "yolo"}` — answered by an **old server process** started in the morning (before the model change) that was still holding port 5000. It was stopped. |
| 2 | HTTP 502 `headcount_failed` after 60.9 s — Gemini read timeout; the message tells the lecturer to enter the number manually |
| 3 | HTTP 502 `headcount_failed` after 60.7 s — same |

The fallback path (502 → manual entry, FR-11) worked as designed. A successful `method: "gemini"` answer through the endpoint was **not** obtained in this session (TBD — retry when Gemini is less loaded).

## 4. Flare vs. no flare (same class, same day)

| Method | class_p32 (no flare, true 45) | class_p34_flare (flare, true 46) |
|---|---|---|
| Gemini 3.5 Flash | 43 (main run), 45 (earlier run), 52 (probe) | timeout (main run), 45 (earlier run) |
| Gemini Flash Lite | 68 | 55 |
| OpenCV | 15 | 13 |
| YOLO | 13 | 14 |

With these photos the flare made no clear difference: Gemini 3.5 Flash counted the flare photo within 1 person when it answered; OpenCV and YOLO were far off on both photos, with or without flare. One pair of photos is too little to conclude that flare never matters.

## 5. Would the trust rule give GREEN for an honest class?

Trust rule (`TrustEvaluator`): tolerance = max(2, ⌈10% of headcount⌉). Honest class = every present student scanned, so scans = true count and the method's number is the headcount.

| Method (run) | class_p2 | class_p24 | class_p32 | class_p34_flare |
|---|---|---|---|---|
| Gemini 3.5 Flash (main) | GREEN | — (failed) | GREEN | — (failed) |
| Gemini 3.5 Flash (earlier) | GREEN | — (failed) | GREEN | GREEN |
| Gemini Flash Lite | GREEN | YELLOW | YELLOW | YELLOW |
| OpenCV | RED | RED | RED | RED |
| YOLO | RED | RED | RED | RED |

OpenCV and YOLO find about a third of the students (heads turned down, people hidden behind others, small faces far from the camera). An honest class would get a **false RED** alarm with them. They are useful only to show that the pipeline works offline, not to verify attendance in a lecture hall.

## 6. Conclusion (first evaluation, before the latency work)

Gemini 3.5 Flash is the only method accurate enough for verification (error 0–2 people, always GREEN for an honest class) and stays the default (`HEADCOUNT_PROVIDER=auto` with a key). It is slow (9–57 s) and was overloaded on 3 of 9 calls (timeout or HTTP 503), so **manual entry is the real fallback for the demo**; OpenCV and YOLO are kept as offline fallbacks only for when there is no internet, and their numbers must not be trusted (false RED). Photo tip for the demo: take the photo from the front of the room at head height with the whole class in the frame, avoid pointing at the projector light, and if Gemini does not answer within a minute, type the number by hand.

**Superseded by section 7:** the default is now `gemini-3.5-flash-lite` with thinking level `high`.

## 7. Latency: model and thinking level (branch `fix/gemini-latency`)

**Problem:** Gemini 3.5 Flash was accurate but too slow for a live demo (30–57 s per photo, and 3 of 9 calls failed with a timeout at 60 s or HTTP 503).

**Method:** same day, same photos and prompt as the app, probe script calling `generateContent` directly. The thinking level was sent as `generationConfig.thinkingConfig.thinkingLevel`. This field was accepted: `high` produced thousands of thought tokens. An invalid value was rejected with HTTP 400 ("Invalid value at 'generation_config.thinking_config.thinking_level' ... \"banana\""). `minimal` on `gemini-flash-latest` was rejected with HTTP 400 ("Thinking level MINIMAL is not supported for this model"). The allowed levels per model were taken from the official thinking docs page (aistudio.google.com/docs/thinking). That page also says that from 1 December 2026, requests to `gemini-2.5-flash` are routed to `gemini-3.5-flash-lite`.

### 7.1 Every call (error = count − true)

| Model | Thinking | Photo (true) | Results: error, time |
|---|---|---|---|
| gemini-3.5-flash-lite | minimal | p32 (45) / p2 (38) | +20, 2.0 s / +7, 1.5 s |
| gemini-3.1-flash-lite | minimal | p32 / p2 | +16, 4.7 s / +7, 1.6 s |
| gemini-flash-lite-latest | minimal | p32 / p2 | +19, 1.4 s / +4, 1.4 s |
| gemini-3.5-flash-lite | low | p32 / p2 | +16, 1.5 s / 0, 1.4 s |
| gemini-3.5-flash-lite | medium | p32 | −2, −3, −2, −3, −2, +10, −1 (4.4–5.8 s); via the endpoint: +16 (8.8 s), −4 (6.4 s) |
| gemini-3.5-flash-lite | medium | p2 | 0, 0, +1 (5.7–9.2 s) |
| gemini-3.5-flash-lite | medium | p24 (38) / p34_flare (46) | −4, −4 (3.2–7.3 s) / −2, −3 (8.4–8.6 s) |
| gemini-3.5-flash-lite | high | p32 | +1, +1, −1, −1, −3 (5.2–14.2 s) |
| gemini-3.5-flash-lite | high | p2 | +1, +4, −1, +3 (7.5–23.3 s) |
| gemini-3.5-flash-lite | high | p24 / p34_flare | −4, −7 (5.1–17.0 s) / −4, −3 (6.3–19.3 s) |
| gemini-3.5-flash | minimal / low / default | p32, p2 | all failed: HTTP 503 "high demand" (1.5–28.2 s) |
| gemini-3.6-flash | minimal | p32, p2 | HTTP 503 and HTTP 429 (quota) |
| gemini-3.8-flash | low | p2 | 0 (81.7 s); p32: HTTP 503 |
| gemini-3.1-flash-lite | high | p32, p2 | HTTP 503 |

### 7.2 Summary (`gemini-3.5-flash-lite`)

| Thinking | Calls | Mean abs. error, all photos | Mean abs. error, p32 + p2 | Largest error | Time per call | Failed calls |
|---|---|---|---|---|---|---|
| minimal | 2 | 13.5 | 13.5 | +20 | 1.5–2.0 s | 0 |
| medium | 16 | 3.6 | 3.7 | +16 | 3.2–9.2 s | 0 |
| **high** | 13 | **2.6** | **1.8** | −7 | 5.1–23.3 s (mean 11.6 s) | 0 |

### 7.3 Real endpoint test with the chosen setting

The server on branch `fix/gemini-latency` (`GEMINI_MODEL=gemini-3.5-flash-lite`, `GEMINI_THINKING=high`, timeout 90 s) was tested with `POST /api/sessions/<id>/headcount` and photo class_p32 (true 45):

| Try | HTTP | Time | JSON |
|---|---|---|---|
| 1 | 200 | 8.6 s | `{"headcount": 43, "method": "gemini", "ok": true}` |
| 2 | 200 | 7.6 s | `{"headcount": 42, "method": "gemini", "ok": true}` |
| 3 | 200 | 7.4 s | `{"headcount": 43, "method": "gemini", "ok": true}` |

### 7.4 Decision

- **Default: `gemini-3.5-flash-lite` + thinking `high`.** It is the fastest setting with a mean error of 2 people or less on the test photos (1.8 on p32 + p2). It answered 13 of 13 probe calls and 3 of 3 endpoint calls. Typical time is 5–12 s, compared with 30–57 s before. The fast settings (`minimal` / `low`) overcount by up to 20, and `medium` had outliers of +10 and +16. No regular Flash model could be measured properly today (HTTP 503 / 429).
- **Configurable** in `.env`: `GEMINI_MODEL`, `GEMINI_THINKING` (minimal / low / medium / high; empty = model default). **Request timeout raised to 90 s.**
- **Limitation:** the error is not always 2 or less. On p24 the largest error was −7, and for an honest class of 38 with headcount 31 the tolerance is 4, so that one call would have shown **RED**. The method usually undercounts slightly.
- **No automatic runtime fallback to OpenCV/YOLO** when Gemini fails during a lecture (HTTP 503, timeout). They found only about a third of the students (section 3, false RED), so a wrong number is worse than no number. The app answers 502 and the lecturer types the number (FR-11). In `auto` mode, OpenCV/YOLO are used only when no Gemini key is configured (offline setup).
- **Lecturer page:** while counting, it shows "סופר... זה יכול לקחת עד דקה" and the count button is disabled until the answer arrives. On failure, the existing manual-entry message is shown.
