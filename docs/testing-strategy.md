# Testing Strategy: Smart Classroom Tools

**Course:** Introduction to Software Engineering (OOP / OOD), Ariel University, Ex2
**Team:** Liel Avidor, Sagi Azuz
**Related:** [SoW](SoW.md) · [SRS](SRS.md) · implementation in [`attendance/`](../attendance/)

---

## 1. Goals and principles
- Every implemented requirement (FR-1..FR-15) has at least one automated test. Section 4 shows which test covers it.
- Tests run **offline and fast** (about 2 s). They need no network, no API key, no ML model download, and no real student data.
- **Dependency injection makes this possible.** `create_app(db_path, roster_path, secret, counter, period)` receives a temporary SQLite file, a test roster written to `tmp_path`, a fixed secret and a fake headcount counter. `TokenManager` receives a fake clock, so tests move time forward without sleeping.
- All tests must pass before every commit (NFR-11).

## 2. Test levels

| Level | What it checks | Tool / where |
|---|---|---|
| **Unit** | One core class alone (token rules, trust rule, registry duplicate rules, roster parsing, report layout, counters) | pytest, `tests/test_core.py`, part of `tests/test_fr_coverage.py` |
| **Integration** | The HTTP API together with all core classes and a temporary SQLite file, through Flask's test client (`app.test_client()`) | pytest, `tests/test_api.py`, part of `tests/test_fr_coverage.py` |
| **Acceptance** | The SoW acceptance criteria AC-1..AC-8 (section 7) | automated tests for AC-1, AC-3..AC-6; manual tests for AC-2, AC-7, AC-8 |
| **Manual demo tests** | Things the test client cannot check: real phone cameras, HTTPS tunnel, projector, real photos, Excel in Hebrew | checklist in section 8, results filled in by the team (TBD) |
| **Docs traceability** | The documents stay consistent: every SRS FR appears in this file, every use case cites a real FR, every core class appears in the diagrams | `tests/test_docs_traceability.py` |

## 3. Test files and how to run

| File | Contents | Count |
|---|---|---|
| `attendance/tests/test_core.py` | Original unit tests (TokenManager, TrustEvaluator, AttendanceRegistry, Roster, `parse_count`, ReportGenerator) | 21 (incl. 6 parametrized cases of `test_trust_levels`) |
| `attendance/tests/test_api.py` | Original integration tests through the Flask test client, with a `FakeCounter` | 6 |
| `attendance/tests/test_fr_coverage.py` | New tests written for this document, to close the gaps found while mapping FRs to tests (TDD: test first, then map) | 33 |
| `attendance/tests/test_robustness.py` | Regression tests for the bugs found in wave 1 and in the real-photo evaluation (written red first, then fixed — see §6) | 14 |
| `attendance/tests/test_compare_headcount.py` | Helpers of the headcount comparison tool (`tools/compare_headcount.py`): errors, means, trust level for an honest class | 6 |
| `attendance/tests/test_gemini_latency.py` | Gemini thinking level + 90 s timeout, no runtime model fallback, lecturer page disables the count button while counting | 10 |
| `attendance/tests/test_name_picker.py` | Mobile-safe name picker: normalize/match rules, JS parity, served page (see §6) | 28 |
| `attendance/tests/test_public_url.py` | Join QR uses `PUBLIC_BASE_URL` via `GET /api/config`; lecturer page warns when opened via localhost (see §6) | 6 |
| `attendance/tests/test_red_retake_hint.py` | RED trust level adds the retake-photo hint on the lecturer page and in the Excel summary (see §6) | 8 |
| `attendance/tests/test_readme_links.py` | Every relative link in the root README exists, and README links every `docs/*.md` | 28 |
| `attendance/tests/test_projector_network_error.py` | Projector: network / non-JSON / 5xx → "בעיית רשת – מנסה שוב...", "אין הרשאה" only for a JSON 403/404, message cleared after a good refresh, refresh when the tab becomes visible (see §6) | 6 |
| `attendance/tests/test_online_sheet.py` | FR-15 online spreadsheet: `AttendanceSheet` rows/counts/CSV, sheet API + CSV download with admin key, sheet page (3 s refresh, CSV button), link from the lecturer page | 13 |
| `attendance/tests/test_homework_review_poc.py` | Feature 5 proof of concept (`tools/homework_review_poc.py`, not part of the web app): repo column found by content, URL parsing, file choice, GitHub + Gemini faked, key never in errors, grade clamped, anonymous report (Repo A/B/C) | 23 |
| `attendance/tests/test_docs_traceability.py` | Docs traceability checks (from branch `feature/traceability-tests`) | 48 |

**Measured result** (2026-11-30, Windows, Python venv, opencv-python 4.14.0):
`21 + 6 + 33 + 14 + 6 + 10 + 28 + 6 + 8 + 28 + 6 + 13 + 23 + 48 = 250 tests → 250 passed, 0 xfailed` (`python -m pytest -q`).

How to run:
1. `cd attendance`
2. Activate the venv: `.venv\Scripts\activate` (Windows) or `source .venv/bin/activate` (macOS/Linux)
3. `python -m pytest -q`

`pytest.ini` sets `pythonpath = .` and `testpaths = tests`, so no extra setup is needed.

## 4. Traceability: requirements → tests

File prefixes: `test_core.py`, `test_api.py`, `test_fr_coverage.py` are all in `attendance/tests/`.

### 4.1 Functional requirements, Feature 1 (implemented)

| FR | Automated tests (file::function) | Not automated → manual (§8) |
|---|---|---|
| **FR-1** Open session | `test_fr_coverage.py::test_fr1_open_session_returns_id_key_and_default_course`; used by every API test via `open_lecture` | Lecturer page form |
| **FR-2** Rotating projector QR | `test_core.py::test_token_changes_every_period_and_is_session_bound`, `test_core.py::test_qr_payload_roundtrip_and_malformed`, `test_fr_coverage.py::test_fr2_qr_endpoint_payload_countdown_and_live_count`, `test_fr_coverage.py::test_fr2_seconds_left_follows_clock`, `test_api.py::test_pages_served` | 1 s polling, countdown bar, "join" QR drawn on the projector, `test_public_url.py` (join QR address) |
| **FR-3** Token validity | `test_core.py::test_token_valid_now_and_in_grace_window`, `test_core.py::test_token_changes_every_period_and_is_session_bound`, `test_core.py::test_forged_token_and_other_secret_rejected`, `test_core.py::test_qr_payload_roundtrip_and_malformed`, `test_api.py::test_rejections`, `test_fr_coverage.py::test_fr3_empty_secret_is_refused` | A QR photo sent to a phone outside the room |
| **FR-4** Student name selection | `test_name_picker.py::test_normalize_name`, `test_name_picker.py::test_match_names`, `test_name_picker.py::test_match_shows_at_most_8_and_says_more`, `test_name_picker.py::test_match_returns_exact_roster_spelling`, `test_name_picker.py::test_js_uses_the_same_rules_as_python`, `test_name_picker.py::test_scan_page_serves_the_picker_without_datalist`, `test_name_picker.py::test_pick_buttons_are_large_enough_for_fingers`, `test_name_picker.py::test_server_still_checks_the_exact_roster_name`, `test_fr_coverage.py::test_fr4_roster_endpoint_lists_names`, `test_fr_coverage.py::test_fr4_empty_roster_endpoint_and_any_name_accepted`, `test_fr_coverage.py::test_fr4_roster_csv_without_header_and_with_bom`, `test_core.py::test_roster_from_csv`, `test_core.py::test_empty_roster_allows_any_name`, `test_api.py::test_rejections` (`unknown_student`) | Name remembered on the phone (browser `localStorage`) |
| **FR-5** Check-in | `test_fr_coverage.py::test_fr5_check_order`, `test_fr_coverage.py::test_fr5_missing_fields_and_unknown_session`, `test_fr_coverage.py::test_fr5_success_message_and_name_normalised`, `test_api.py::test_rejections`, `test_api.py::test_full_lecture_flow` | Scanning with the camera inside `/scan`; success/error text shown on the phone |
| **FR-6** One check-in per student | `test_core.py::test_rescan_same_device_is_harmless`, `test_core.py::test_name_cannot_be_registered_from_second_device`, `test_fr_coverage.py::test_fr6_rescan_same_device_returns_200_not_flagged` | — |
| **FR-7** One student per device | `test_core.py::test_same_device_cannot_register_two_students`, `test_core.py::test_name_cannot_be_registered_from_second_device`, `test_core.py::test_device_can_attend_different_lectures`, `test_api.py::test_rejections`, `test_fr_coverage.py::test_fr7_both_duplicate_rules_return_409_and_flag`, `test_fr_coverage.py::test_fr7_flag_kinds_kept_after_rejection` | — |
| **FR-8** Lecturer authorization | `test_api.py::test_lecturer_endpoints_need_admin_key`, `test_fr_coverage.py::test_fr8_close_needs_key_and_key_works_as_query_param`, `test_api.py::test_full_lecture_flow` (`?key=` on report), `test_robustness.py::test_admin_key_uses_constant_time_compare`, `test_robustness.py::test_odd_admin_keys_are_rejected_not_crashing` | Known limitation: the key is visible in the report link (§6) |
| **FR-9** Live status | `test_fr_coverage.py::test_fr9_status_fields_and_last_8_recent`, `test_api.py::test_full_lecture_flow` | 2 s refresh of the lecturer page |
| **FR-10** Photo headcount | `test_api.py::test_full_lecture_flow`, `test_api.py::test_fake_attendance_turns_red`, `test_fr_coverage.py::test_fr10_failing_model_returns_502_and_saves_nothing`, `test_fr_coverage.py::test_fr10_no_photo_and_too_large_photo`, `test_fr_coverage.py::test_fr10_nfr3_photo_not_written_to_disk`, `test_fr_coverage.py::test_fr10_build_counter_factory_choice`, `test_fr_coverage.py::test_headcount_service_is_abstract`, `test_fr_coverage.py::test_gemini_counter_with_mocked_http`, `test_fr_coverage.py::test_gemini_counter_requires_key`, `test_fr_coverage.py::test_yolo_counter_with_fake_ultralytics`, `test_core.py::test_parse_count`, `test_fr_coverage.py::test_fr10_build_counter_real_opencv`, `test_fr_coverage.py::test_opencv_counter_offline`, `test_robustness.py::test_auto_falls_back_to_opencv_when_yolo_fails_to_load`, `test_robustness.py::test_explicit_yolo_still_reports_its_error`, `test_robustness.py::test_too_large_photo_returns_json_413_in_hebrew`, `test_robustness.py::test_requirements_pin_opencv_below_5`, `test_gemini_latency.py::test_default_thinking_level_is_sent`, `test_gemini_latency.py::test_thinking_level_is_configurable`, `test_gemini_latency.py::test_empty_thinking_sends_no_generation_config`, `test_gemini_latency.py::test_build_counter_reads_model_and_thinking_from_env`, `test_gemini_latency.py::test_runtime_gemini_failure_does_not_fall_back_to_a_model`, `test_gemini_latency.py::test_lecturer_page_disables_count_button_while_counting`, `test_compare_headcount.py` (comparison tool helpers) | Real accuracy and latency on real class photos: measured in [headcount-results.md](headcount-results.md) |
| **FR-11** Manual headcount | `test_api.py::test_closed_session_and_manual_headcount`, `test_fr_coverage.py::test_fr11_manual_rejects_non_integer_and_replaces_value`, `test_robustness.py::test_empty_manual_count_asks_for_a_number`, `test_robustness.py::test_no_photo_and_no_count_field_still_says_no_photo` | — |
| **FR-12** Trust evaluation | `test_core.py::test_trust_levels` (6 cases), `test_core.py::test_trust_unknown_without_photo_and_tolerance_scales`, `test_core.py::test_trust_score`, `test_fr_coverage.py::test_fr12_tolerance_rounds_up_and_boundaries`, `test_fr_coverage.py::test_fr12_yellow_through_api`, `test_api.py::test_fake_attendance_turns_red`, `test_api.py::test_full_lecture_flow` | Colours on the lecturer screen, `test_red_retake_hint.py` (RED → retake hint) |
| **FR-13** Close registration | `test_api.py::test_closed_session_and_manual_headcount`, `test_fr_coverage.py::test_fr13_closed_flag_visible_to_projector_and_status`, `test_fr_coverage.py::test_fr5_check_order` | Projector dims the QR and shows "registration closed" |
| **FR-14** Excel report | `test_core.py::test_report_has_all_students_and_status`, `test_api.py::test_full_lecture_flow`, `test_fr_coverage.py::test_fr14_report_filename_rtl_and_summary_fields`, `test_fr_coverage.py::test_fr14_report_marks_names_not_in_roster_and_empty_flags` | File opens in Excel, Hebrew text and right-to-left layout look correct |
| **FR-15** Online spreadsheet | `test_online_sheet.py::test_rows_list_whole_roster_in_order_then_extra_names`, `::test_empty_roster_lists_only_checked_in_names_without_note`, `::test_summary_counts`, `::test_csv_has_bom_hebrew_headers_and_all_rows`, `::test_csv_neutralizes_formula_names` (4 cases), `::test_sheet_api_requires_admin_key`, `::test_sheet_api_returns_all_students_summary_and_trust`, `::test_sheet_csv_download`, `::test_sheet_page_refreshes_every_3_seconds_and_offers_csv`, `::test_lecturer_page_links_to_the_online_sheet` | The live refresh in a real browser: manual (demo) |

### 4.2 Functional requirements, Features 2–5 (designed only)

| FR | Status |
|---|---|
| FR-20 | designed only — no automated test (not implemented) |
| FR-21 | designed only — no automated test (not implemented) |
| FR-22 | designed only — no automated test (not implemented) |
| FR-23 | designed only — no automated test (not implemented) |
| FR-24 | designed only — no automated test (not implemented) |
| FR-25 | designed only — no automated test (not implemented) |
| FR-26 | designed only — no automated test (not implemented) |
| FR-27 | designed only — no automated test (not implemented) |
| FR-28 | designed only — no automated test (not implemented) |
| FR-29 | designed only — no automated test (not implemented) |
| FR-30 | designed only — no automated test (not implemented) |
| FR-31 | designed only — no automated test (not implemented). Planned: a student's result contains only their own review; the anonymized comparison contains no other student's name, review or code; the identified comparison needs the admin key |

Planned approach if implemented: the same pattern as Feature 1. Unit tests per new core class, Flask test-client tests per endpoint, and a fake summarizer / reviewer Strategy instead of a real LLM (like `FakeCounter`).

### 4.3 Non-functional requirements

| NFR | How it is checked |
|---|---|
| NFR-1, NFR-2 Usability | Manual (§8). Number of taps is AC-2. |
| NFR-3 Privacy (photo) | `test_fr_coverage.py::test_fr10_nfr3_photo_not_written_to_disk` (no new file after upload, only the number is stored); `test_gemini_counter_with_mocked_http` checks the prompt asks only for a count. No face recognition: code review. |
| NFR-4 Privacy (data) | Code review + `git check-ignore attendance/roster/students.csv attendance/.env` (manual). No automated test. |
| NFR-5 Security (tokens) | `test_core.py::test_forged_token_and_other_secret_rejected`, `test_fr_coverage.py::test_fr3_empty_secret_is_refused`. Constant-time comparison: tokens — code review; admin key — `test_robustness.py::test_admin_key_uses_constant_time_compare` (spy on `hmac.compare_digest`). |
| NFR-6 Security (access) | `test_api.py::test_lecturer_endpoints_need_admin_key`, `test_fr_coverage.py::test_fr8_close_needs_key_and_key_works_as_query_param`, `test_fr_coverage.py::test_fr1_open_session_returns_id_key_and_default_course` (keys are unique). HTTPS: manual (§8). |
| NFR-7 Performance | Not measured by tests. `test_gemini_counter_with_mocked_http` checks the 90 s timeout is passed; `test_gemini_latency.py` checks the thinking level. Measured headcount latency: [headcount-results.md](headcount-results.md) §7 (5–23 s, endpoint 7.4–8.6 s). Measured values: TBD. |
| NFR-8 Concurrency | `test_fr_coverage.py::test_nfr8_parallel_checkins_keep_duplicate_rule` (20 threads, one device → exactly 1 accepted, 19 flagged). "104 students in 2 minutes": TBD (manual). |
| NFR-9 Portability | Tests run on Windows (measured). macOS/Linux: TBD. |
| NFR-10 Maintainability | `test_fr_coverage.py::test_headcount_service_is_abstract`, `test_fr_coverage.py::test_fr10_build_counter_factory_choice`; all API tests inject dependencies through `create_app(...)`. |
| NFR-11 Testability | The whole suite: no sleeping (fake clock), no ML model (fake counter). |
| NFR-12 Demo reliability | `test_fr_coverage.py::test_nfr12_sessions_survive_restart`; manual fallback: `test_api.py::test_closed_session_and_manual_headcount`, `test_fr_coverage.py::test_fr10_failing_model_returns_502_and_saves_nothing`. OpenCV fallback: `test_fr_coverage.py::test_opencv_counter_offline`, `test_robustness.py::test_auto_falls_back_to_opencv_when_yolo_fails_to_load` (fixed bugs, §6). Backup video: TBD. |

## 5. Per-class test plan (`attendance/core`)

| Class / function | What to test | Covered by | Gaps |
|---|---|---|---|
| `TokenManager` (token_manager.py) | Token valid in its window and the next; expires after two windows; bound to the session; another secret / guessed token rejected; payload format `ATT:<sid>:<token>`; malformed payloads → `None`; empty secret refused; countdown from the clock | `test_core.py::test_token_valid_now_and_in_grace_window`, `::test_token_changes_every_period_and_is_session_bound`, `::test_forged_token_and_other_secret_rejected`, `::test_qr_payload_roundtrip_and_malformed`; `test_fr_coverage.py::test_fr3_empty_secret_is_refused`, `::test_fr2_seconds_left_follows_clock` | Timing-attack resistance is not testable in a unit test (code review) |
| `AttendanceSession` (registry.py, dataclass) | Fields read back correctly from SQLite (course, admin key, closed, headcount, method) | `test_fr_coverage.py::test_nfr12_sessions_survive_restart`, `::test_fr1_open_session_returns_id_key_and_default_course` | — |
| `Registration` (dataclass) | Name (normalised), device, time of an accepted check-in, in scan order | `test_core.py::test_report_has_all_students_and_status`, `test_fr_coverage.py::test_fr7_flag_kinds_kept_after_rejection`, `::test_fr5_success_message_and_name_normalised` | — |
| `Flag` (dataclass) | Kind + detail + time; kept after a rejected check-in | `test_core.py::test_same_device_cannot_register_two_students`, `test_fr_coverage.py::test_fr7_flag_kinds_kept_after_rejection` | `add_flag()` (public, not used by the app) has no direct test |
| `RegistrationError` | Codes `already_registered`, `name_taken`, `device_used` | `test_core.py::test_rescan_same_device_is_harmless`, `::test_name_cannot_be_registered_from_second_device`, `::test_same_device_cannot_register_two_students` | — |
| `AttendanceRegistry` | Create/get/close session; set headcount; register with both duplicate rules; flags not rolled back; per-session rules; count; persistence after reopen; thread safety | `test_core.py::test_register_and_count`, `::test_same_device_cannot_register_two_students`, `::test_name_cannot_be_registered_from_second_device`, `::test_rescan_same_device_is_harmless`, `::test_device_can_attend_different_lectures`; `test_fr_coverage.py::test_nfr12_sessions_survive_restart`, `::test_nfr8_parallel_checkins_keep_duplicate_rule`, `::test_fr7_flag_kinds_kept_after_rejection` | Disk-full / locked-DB errors not tested |
| `Roster` | CSV with `name` column, without header (first column), Excel BOM; whitespace normalised; blanks and duplicates dropped; missing/empty file → empty roster that accepts any name | `test_core.py::test_roster_from_csv`, `::test_empty_roster_allows_any_name`; `test_fr_coverage.py::test_fr4_roster_csv_without_header_and_with_bom`, `::test_fr4_roster_endpoint_lists_names` | Never tested with the real `students.csv` (privacy rule) |
| `TrustResult` (dataclass) | Level, score, scans, headcount, tolerance, message returned correctly, incl. UNKNOWN case | `test_fr_coverage.py::test_fr12_tolerance_rounds_up_and_boundaries`, `::test_fr9_status_fields_and_last_8_recent` | — |
| `TrustEvaluator` | Tolerance max(2, ⌈10%⌉) incl. rounding up; GREEN/YELLOW/RED with exact boundaries; UNKNOWN; score; Hebrew message | `test_core.py::test_trust_levels`, `::test_trust_unknown_without_photo_and_tolerance_scales`, `::test_trust_score`; `test_fr_coverage.py::test_fr12_tolerance_rounds_up_and_boundaries`, `::test_fr12_yellow_through_api` | Custom `min_tolerance` / `tolerance_ratio` values not tested |
| `AttendanceSheet` | Whole roster in order, then checked-in names not in the roster (note), empty roster = only checked-in names; counts present/absent/total; CSV with BOM and Hebrew headers; formula-like names start with `'` (CSV injection) | `test_online_sheet.py` (core tests) |
| `ReportGenerator` | Three sheets with Hebrew names; RTL on all sheets; every roster student present/absent; extra names marked "not in roster"; flags sheet (and "no alerts" row); summary values; status colour | `test_core.py::test_report_has_all_students_and_status`; `test_fr_coverage.py::test_fr14_report_filename_rtl_and_summary_fields`, `::test_fr14_report_marks_names_not_in_roster_and_empty_flags` | Cell colours and print settings are not asserted; visual check is manual |
| `HeadcountError` | Raised for no number in answer, missing Gemini key, Gemini HTTP error / bad JSON, unreadable image (OpenCV) | `test_core.py::test_parse_count`; `test_fr_coverage.py::test_gemini_counter_requires_key`, `::test_gemini_counter_with_mocked_http`, `::test_opencv_counter_offline` | — |
| `HeadcountService` (abstract Strategy) | Cannot be instantiated without `count()`; any subclass plugs into the app | `test_fr_coverage.py::test_headcount_service_is_abstract`; `FakeCounter` in `test_api.py` and `test_fr_coverage.py` | — |
| `GeminiCounter` | Needs a key; sends a JPEG (downsized) + count-only prompt, thinking level (default `high`, `GEMINI_THINKING`), timeout 90 s; parses "There are 12 people" → 12; HTTP 500, empty candidates, answer without number → `HeadcountError` | `test_fr_coverage.py::test_gemini_counter_requires_key`, `::test_gemini_counter_with_mocked_http` (`requests.post` is mocked) | Real Gemini call and accuracy: manual / tools report (TBD) |
| `YoloCounter` | Asks for class 0 (person) with confidence 0.25, returns number of boxes; `ImportError` when ultralytics is missing (used by the factory) | `test_fr_coverage.py::test_yolo_counter_with_fake_ultralytics` (fake `ultralytics` module); fallback in `::test_fr10_build_counter_factory_choice` | Real model (not installed in the venv) and accuracy: TBD |
| `OpenCVFaceCounter` | Loads the Haar cascade; blank image → 0; unreadable bytes → `HeadcountError` | `test_fr_coverage.py::test_opencv_counter_offline` (real cv2, no network) | Needs opencv-python 4.x (pinned `<5`, §6) |
| `build_counter` (factory function) | `gemini` / `yolo` / `opencv` explicit; case-insensitive; `None` → auto; auto = Gemini if key, else YOLO, else OpenCV; YOLO installed but fails to load → OpenCV (auto only); explicit gemini without key → error | `test_fr_coverage.py::test_fr10_build_counter_factory_choice` (OpenCV/YOLO replaced by fakes), `::test_fr10_build_counter_real_opencv`; `test_robustness.py::test_auto_falls_back_to_opencv_when_yolo_fails_to_load`, `::test_explicit_yolo_still_reports_its_error` | — |

`parse_count` (helper function) is covered by `test_core.py::test_parse_count`. `app.py` routes are covered by the integration tests listed in §4.

## 6. Coverage gaps and found bugs (honest)

**Known bugs:** none open. All tests pass, 0 xfail.

**Fixed bugs** (branch `fix/robustness`; each got a failing test first, then the fix):

| # | Bug | Fix | Tests |
|---|---|---|---|
| 1 | OpenCV fallback did not work with opencv-python 5.x: `requirements.txt` allowed `>=4.8`, pip installed 5.1.0, which has no `cv2.CascadeClassifier`, so `OpenCVFaceCounter()` raised `AttributeError` (was strict xfail). | Pinned `opencv-python>=4.8,<5` (venv now 4.14.0); xfail markers removed. | `test_fr_coverage.py::test_fr10_build_counter_real_opencv`, `::test_opencv_counter_offline`; `test_robustness.py::test_requirements_pin_opencv_below_5` |
| 2 | `build_counter("auto")` fell back to OpenCV only on `ImportError`; if YOLO was installed but its model failed to load (e.g. offline download), every photo got 502. | `auto` falls back to OpenCV on any load error; explicit `yolo` still raises. | `test_robustness.py::test_auto_falls_back_to_opencv_when_yolo_fails_to_load` (3 cases), `::test_explicit_yolo_still_reports_its_error` |
| 3 | A photo over 15 MB returned Flask's HTML 413 page; the lecturer page could not show a message. | JSON 413, code `too_large`, Hebrew message "התמונה גדולה מדי ...". | `test_robustness.py::test_too_large_photo_returns_json_413_in_hebrew` |
| 4 | "שמור מספר" with an empty field answered "לא התקבלה תמונה" (no photo). | Empty `count` field → 400 "יש להזין מספר"; a request with neither field still gets "לא התקבלה תמונה". | `test_robustness.py::test_empty_manual_count_asks_for_a_number`, `::test_no_photo_and_no_count_field_still_says_no_photo` |
| 5 | Admin key compared with `!=` (not constant time). | `hmac.compare_digest` on UTF-8 bytes (any key text is safe). | `test_robustness.py::test_admin_key_uses_constant_time_compare`, `::test_odd_admin_keys_are_rejected_not_crashing` (3 cases) |

**Known limitation (accepted for the KISS demo):** the report download link carries the admin key as `?key=...`, so it can stay in the browser history of the lecturer's device. Accepted because the link is used only on the lecturer's own device and the key is valid for one lecture only. See SRS threats table (T7).

**Fixed bug (found in the first phone test):** the scan page used an HTML datalist for the names; on the phone the list appeared but tapping a name did not select it. Replaced by a search box + up to 8 large name buttons (`static/name_match.js`, same rules as `core/name_search.py`); Scan is disabled until a name is tapped. Tests: `tests/test_name_picker.py`. The JavaScript itself is not executed by the tests (no JS runtime installed); the Python mirror is unit-tested and a parity test compares the constants. Real phones: manual checklist (§8).

**Fixed bug (found in the phone test):** the projector's "join" QR was built from `location.origin`, so a projector opened via `http://localhost:5000` showed `http://localhost:5000/scan`, which phones cannot open. Fix (branch `fix/public-url`): `PUBLIC_BASE_URL` in `.env` → `GET /api/config` → used for the join QR and the printed address when set; the lecturer page warns "סטודנטים לא יוכלו להיכנס דרך localhost – פתחו דרך כתובת ה-https" when opened via localhost with it empty. Tests: `tests/test_public_url.py`.

**Fixed weakness (found in the headcount evaluation):** Gemini once undercounted an honest class by 7 (`headcount-results.md` §7) → a false RED. With RED the lecturer page and the Excel summary now add "ייתכן שהספירה מהתמונה חסרה – מומלץ לצלם שוב מזווית שרואים את כל השורות" (`TrustResult.hint`, branch `fix/red-retake-hint`). Tests: `tests/test_red_retake_hint.py`.

**Fixed bug (found in the university Wi-Fi rehearsal):** after a ~36 s tunnel drop the projector showed "אין הרשאה / ההרצאה לא נמצאה" (its message for any failed answer) and never cleared it; a hidden tab refreshed only once a minute. Fix (branch `fix/projector-network-error`): network errors and non-JSON / 5xx answers show "בעיית רשת – מנסה שוב..."; "אין הרשאה" only for a JSON 403/404 from our server; the message clears after the next good refresh; the page refreshes when its tab becomes visible again. Tests: `tests/test_projector_network_error.py` (page source + real JSON 403 answers; the JavaScript itself is not executed).

**Known limitation:** two students with exactly the same name in `students.csv` appear once (`Roster` drops duplicates), so only one of them can check in. Workaround: add a distinguishing letter in the CSV.

**Observations (no test marked as failing, because the SRS does not require otherwise):**
- The success message uses the name as typed (after `strip()`), while the stored name has inner spaces normalised. Only the display text differs.
- `POST /api/sessions` with `{"course": null}` would raise a server error (`None.strip()`). The lecturer page always sends a string, so this cannot happen from the UI.

**Not covered by automated tests:**
- Browser JavaScript in `static/*.html` (camera scanning, QR drawing, polling, `localStorage`). → manual §8.
- Real accuracy of the headcount models on real photos. → tools report, values TBD.
- Performance targets (NFR-7) and a real 104-student load (NFR-8). → TBD.
- HTTPS / cloudflared, real Android and iPhone browsers. → manual §8.

**How external models are tested:** no test calls a real model or the network.
- Gemini: `requests.post` is replaced with a fake that returns prepared responses.
- YOLO: a fake `ultralytics` module is put in `sys.modules`, so nothing is downloaded.
- OpenCV: runs for real (the cascade ships inside opencv-python 4.x, no network).
- The app itself is always tested with `FakeCounter` (a `HeadcountService` that returns a fixed number or raises).

## 7. Acceptance criteria (SoW)

| AC | Check | Result |
|---|---|---|
| AC-1 All automated tests pass | `python -m pytest -q` | 250 passed, 0 xfailed (incl. the 27 original tests) |
| AC-2 1 tap (saved name) / ≤3 taps (first time) | Manual on a phone | TBD |
| AC-3 QR older than two periods rejected | `test_core.py::test_token_valid_now_and_in_grace_window` + manual | Automated: pass. Manual: TBD |
| AC-4 Report with Summary/Attendance/Flags, every roster student | `test_core.py::test_report_has_all_students_and_status`, `test_fr_coverage.py::test_fr14_report_filename_rtl_and_summary_fields` + open the file | Automated: pass. Manual: TBD |
| AC-5 Trust level + 0–100 score after headcount | `test_fr_coverage.py::test_fr9_status_fields_and_last_8_recent`, `test_api.py::test_full_lecture_flow` + manual | Automated: pass. Manual: pass – rehearsal: YELLOW with score 5/100 after the photo |
| AC-6 Second student from same phone rejected and in Flags sheet | `test_core.py::test_report_has_all_students_and_status`, `test_fr_coverage.py::test_fr7_both_duplicate_rules_return_409_and_flag` + manual | Automated: pass. Manual: pass – rehearsal: blocked, 1 suspicious attempt on the lecturer page and counted in the Summary sheet; Flags sheet: not checked – TBD |
| AC-7 Works on real phones over HTTPS | Manual §8 | Pass on Wi-Fi: S23 Ultra / Chrome (home + university Wi-Fi), iPhone 13 Pro / Safari (university Wi-Fi). Cellular data: failed (page did not open) |
| AC-8 Full flow in ≤10 minutes | Demo rehearsal | TBD |

## 8. Manual test checklist (demo)

Setup: `python app.py`, then `cloudflared tunnel --url http://localhost:5000`; open the `https://…trycloudflare.com` address. Results are filled in by the team after a real test. Full rehearsal on the university Wi-Fi: 2026-11-30 (details in [conclusion.md](conclusion.md) §3.2).

| # | Test | Expected | Android | iPhone |
|---|---|---|---|---|
| M1 | Open the `/scan` link through the cloudflared HTTPS address | Page loads, Hebrew RTL | Pass (S23 Ultra / Chrome, home + university Wi-Fi) | Pass (iPhone 13 Pro / Safari, university Wi-Fi) |
| M2 | Camera permission prompt on first Scan | Browser asks; after "Allow" the camera preview appears | Pass – camera opened (S23 Ultra / Chrome) | Pass – camera worked (iPhone 13 Pro, it checked in) |
| M3 | Camera permission denied | A clear error message, no crash | TBD | TBD |
| M4 | Pick a name; reload the page | Name is remembered (FR-4) | TBD | TBD |
| M5 | Scan the QR on the projector from ~3 m / back row | Check-in success message (FR-5) | TBD | TBD |
| M6 | Scan the QR with the normal camera app | Plain text `ATT:…`, no link opens (T2) | TBD | TBD |
| M7 | Photo of the QR, scanned from the photo after >20 s | Rejected "code changed" (FR-3, AC-3) | TBD | TBD |
| M8 | Same phone, second name | Rejected; appears in Flags (FR-7, AC-6) | Pass (S23 Ultra, rehearsal): blocked, 1 suspicious attempt on the lecturer page and in the Summary sheet; Flags sheet: not checked – TBD | Not tested |
| M9 | Taps count: saved name / first time | 1 / ≤3 taps (AC-2) | TBD | TBD |

| # | Lecturer / projector test | Expected | Result |
|---|---|---|---|
| M10 | Projector page full-screen; QR changes every 10 s; countdown bar and live count update | FR-2 | TBD |
| M11 | Projector "join" QR opens `/scan` on a phone | FR-2 | Join QR showed the https address, not localhost (confirmed); opening it with a phone's normal camera: not recorded – TBD |
| M12 | Lecturer page refreshes the count every 2 s; last names shown | FR-9 | TBD |
| M13 | Class photo, good light, whole class in frame | Count close to the real number; method shown | Rehearsal, `class_p32` (true 45): 1st try "אין חיבור לשרת" (transient), 2nd try 41, method gemini |
| M14 | Class photo, poor light / far back rows | Record the count vs. real number (tools report) | TBD |
| M15 | Model fails (no internet / no key) | Error suggests manual entry; manual count saves with method `manual` (FR-10, FR-11) | Observed once (transient "אין חיבור לשרת", manual entry suggested); pressing again worked |
| M16 | Trust colour GREEN / YELLOW / RED on screen with a manual count | Matches FR-12 | Pass: YELLOW after the photo (41 heads, 2 scans, score 5/100); GREEN after a manual count of 2 (score 100, "difference 0, tolerance ±2") |
| M17 | Close registration | Projector dims the QR and shows "registration closed"; scans rejected (FR-13) | TBD |
| M18 | Download the report and open it in Excel | Three Hebrew sheets, right-to-left, colours, all students present/absent (FR-14, AC-4) | Summary sheet correct (104 roster, 2 scans, manual 2, GREEN, 1 suspicious attempt); Attendance sheet: not recorded – TBD; Flags sheet: not checked – TBD |
| M19 | Restart the server during a lecture | Lecturer page restores the open lecture; check-ins kept (NFR-12) | TBD |
| M20 | Full flow timed | ≤10 minutes (AC-8) | TBD |
| M21 | Backup: recorded video of the flow exists | Plays on the class computer | TBD |
