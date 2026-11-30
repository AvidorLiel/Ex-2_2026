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
| `attendance/tests/test_readme_links.py` | Every relative link in the root README exists, and README links every `docs/*.md` || 34 |
| `attendance/tests/test_projector_network_error.py` | Projector: network / non-JSON / 5xx → "בעיית רשת – מנסה שוב...", "אין הרשאה" only for a JSON 403/404, message cleared after a good refresh, refresh when the tab becomes visible (see §6) | 6 |
| `attendance/tests/test_online_sheet.py` | FR-15 online spreadsheet: `AttendanceSheet` rows/counts/CSV, sheet API + CSV download with admin key, sheet page (3 s refresh, CSV button), link from the lecturer page | 13 |
| `attendance/tests/test_homework_review_poc.py` | Feature 5 proof of concept (`tools/homework_review_poc.py`, not part of the web app): repo column found by content, URL parsing, file choice, GitHub + Gemini faked, key never in errors, grade clamped, anonymous report (Repo A/B/C) | 23 |
| `attendance/tests/test_docs_traceability.py` | Docs traceability checks (from branch `feature/traceability-tests`); the count grows with the number of FR ids and core classes | 89 |
| `attendance/tests/test_plugin_hooks.py` | Feature-module foundation: features discovered with a context, `is_checked_in` needs name + device, extra Excel sheets, pages load `plugins.js`, `/api/plugins`, pages emit `lecture` / `checkin` | 11 |
| `attendance/tests/test_courses.py` | FR-16 courses: `CourseRegistry`, `CourseSummary`, course API, isolation (403), course Excel, old flow without a course | 11 |
| `attendance/tests/test_llm.py` | `core/llm.py`: settings sent, JSON mode, errors never contain the key, missing key, bad JSON | 7 |
| `attendance/tests/test_comments.py` | FR-20..22: `CommentBoard` rules (length, rate limit with a fake clock, anonymous, projector) + API + Excel sheet + summary signal + plugin files (textContent) | 32 |
| `attendance/tests/test_polls.py` | FR-23..25: `PollRepository` rules + API (409/403/404) + Excel sheet + summary signal + plugin files | 39 |
| `attendance/tests/test_lecture_summary.py` | FR-26..28: VTT cleaning, prompt, Files API order upload → ACTIVE → generate → delete (also on failure), size/type limits, nothing written to disk, only the summary in the DB, .md, Excel sheet (Gemini faked) | 40 |
| `attendance/tests/test_homework.py` | FR-29..31: assignments, submission rules, one review per submission + one anonymized ranking, unreadable repo, key never leaked, "mine" only from the same device, course isolation, Excel sheet (GitHub + Gemini faked) | 25 |
| `attendance/tests/test_homework_links.py` | fix/homework-links: deadline in the future and ≤ 1 year (Israel time), late submissions accepted and marked "הוגש באיחור" (lecturer API + Excel), open assignments after check-in (only for the checked-in name + device), student links from `PUBLIC_BASE_URL` + copy + QR | 15 |
| `attendance/tests/test_ux_batch.py` | fix/ux-batch: course switch clears the lecture view, comments per lecture + answered toggle (Excel keeps all), empty course message, course access link, shared copy feedback, projector layout modes | 9 |
| `attendance/tests/test_homework_v2.py` | fix/homework-v2: detailed deadline messages (server + same texts in the form), PDF validation / storage / review as a PDF part (unreadable → never invented), text answers, duplicate title, close / delete, tercile-only student comparison from 5 reviewed | 28 |
| `attendance/tests/test_reopen.py` | fix/reopen-registration: reopen after close (registry + route, admin key), check-ins continue and old ones stay, projector QR back, Excel close/reopen times, "נרשם אחרי סגירה" mark (Excel + online sheet), lecturer button + confirm text | 8 |
| `attendance/tests/test_ui_theme.py` | feature/ui-theme: theme.css + viewport on every page, colour tokens, offline font fallback, text contrast ≥ 4.5:1 (computed), lecturer navigation (course selector + tabs, old `/course` URL), welcome + empty states, hints as text, questions switch + filter tabs, errors under fields, duplicate titles blocked (same course only; closed keeps / deleted frees), title / PDF messages (server), compact course summary, table search / chips / sort, no horizontal scroll | 46 |
| `attendance/tests/test_live_relay.py` | Threat T12 "live relay": 20 people in the photo, 23 valid scans (3 friends scanning a relayed QR at home) → RED, unit + end to end | 2 |
| `attendance/tests/test_repo_layout.py` | chore/repo-clarity: Sagi's prototype moved together to `alternative-platform/` (docker-compose paths still resolve), README run box + CI badge + screenshots, no links to the old root paths | 4 |
| `attendance/tests/test_accounts.py` | feature/accounts: password hash + rules, register / login / logout + cookie flags, login messages, lockout (fake clock), lecturer code, ownership (A cannot see B's course), student → lecturer endpoints 403, old key links + first-lecturer claim, enrollment + check-in with an account, guests setting, CSV roster linking, pages / redirects, student dashboard (own data only), AI labels, logout button, seed script |; logged-in students see only open assignments of their own courses / the current lecture | 20 |
| `attendance/tests/test_homework_scope.py` | fix/homework-course-scope: after check-in only the open (not closed) assignments of the CURRENT lecture's course, course name in the answer, lecture without a course → none, the phone card is rebuilt on every check-in and ignores older answers | 3 |
| `attendance/tests/test_password_rules.py` | feature/accounts: password rules (length 8–128, letter, digit, common list, email local part), confirmation, demo password passes, live checklist + 👁️ in the forms | 10 |
| `attendance/tests/test_lecturer_isolation.py` | FR-42: A does not see B's course, 403 on every course / lecture (attendance, sheet, Excel, QR, close, comments, polls) / assignment endpoint even with B's admin key, old course → first lecturer owner and second blocked, student sees only enrolled courses, ownership text on the lecturer page, seed with a second lecturer (idempotent), README roles section without secrets | 8 |
| `attendance/tests/test_lockout.py` | Lockout fix: per email (lower-case), SQLite (survives a restart), slow attempts count, locks the right password too, other IPs do not help, success resets | 3 |
| `attendance/tests/test_caps.py` | Mixed-case email registers / logs in; no auto-capitalize on email / password; Caps Lock warning | 2 |
| `attendance/tests/test_nav.py` | Navigation bar on every page, "🏠 דף הבית" first for every role, role links, logout for students, ☰ menu, projector way back | 5 |
| `attendance/tests/test_ai_score.py` | AI score for the lecturer only (student API never returns it) | 3 |
| `attendance/tests/test_login_to_submit.py` | Login / sign-up message on an assignment, back to the page, `next` internal only | 3 |
| `attendance/tests/test_roster_link.py` | One roster per course + one-to-one account ↔ name links (claim, flag, waiting list, email auto-link, unlink, 403 for other lecturers) | 12 |
| `attendance/tests/test_reset_demo.py` | reset_demo.py: dated backup (nothing deleted), clean DB, seed with student01-10 linked / 11-15 not | 2 |
| `attendance/tests/test_join_page.py` | No course-join QR (code + "📋 העתק קוד"); a join link → dedicated `/join` page (not the scan page), login and back, join + `already`; a non-attendance code → "זה לא קוד נוכחות..." | 5 |
| `attendance/tests/test_homework_privacy.py` | A student sees only their own submission / feedback (+ tercile): no other names, answers, scores or ranks in `/mine`, `/info`, the dashboard; the lecturer lists are 403 | 1 |
**Measured result** (2026-11-30, Windows, Python venv): `21 + 6 + 33 + 14 + 6 + 10 + 28 + 6 + 8 + 34 + 6 + 13 + 23 + 89 + 11 + 11 + 7 + 32 + 39 + 40 + 25 + 15 + 9 + 28 + 8 + 46 + 2 + 4 + 20 + 3 + 10 + 8 + 3 + 2 + 5 + 3 + 3 + 12 + 2 + 5 + 1 = 651 tests → 651 passed, 0 xfailed` (`python -m pytest -q`).

**Integration / browser smoke (manual script, not in pytest).** On 2026-11-30 the integrated app was checked with a smoke script (temporary DB, the fake example roster, real Gemini): **35 of 35 checks passed** – course + lecture, 2 check-ins, device reuse blocked, comment posted / rate limit 429 / other device 403 / anonymous name hidden on the projector but visible to the lecturer, poll create / second active poll 409 / 2 votes / double vote 409 / results, summary from a short transcript in 5.2 s, .md download, assignment + student page + submission + other device cannot read "mine" (403) + course isolation (403), lecture report with all 7 sheets, course report sheet, online sheet, course dashboard. Every page (lecturer, scan, sheet, projector, course, homework) was loaded in **headless Microsoft Edge** with no JavaScript console errors (the check was verified to catch a deliberate error), and all JS files + inline scripts parse in Edge. **Limitation:** the browser check loads the pages without an open lecture, so plugin cards that appear only after a lecture / check-in event were not clicked through in a browser – manual demo test TBD (§8, M22–M26).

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

### 4.1b Courses (implemented)

| FR | Automated tests (file::function) | Not automated → manual (§8) |
|---|---|---|
| **FR-16** Courses | `test_courses.py::test_course_registry_create_check_key_and_link`, `::test_course_name_is_validated`, `::test_course_summary_counts_each_student_across_lectures`, `::test_create_course_and_open_lectures_in_it`, `::test_course_isolation_between_lecturers`, `::test_course_report_has_course_summary_sheet`, `::test_course_name_required`, `::test_old_flow_without_course_still_works`, `::test_pages` | Course card on the lecturer page and the dashboard in a browser (M22) `test_ui_theme.py::test_course_summary_has_compact_student_rows`, `::test_old_urls_still_work` |
| **FR-17** Reopen registration | `test_reopen.py::test_registry_reopen_and_events`, `::test_reopen_route_needs_admin_key`, `::test_reopen_lets_students_check_in_again_and_keeps_old`, `::test_excel_has_close_reopen_times_and_after_close_mark`, `::test_excel_without_close_has_no_reopen_rows`, `::test_online_sheet_shows_after_close_note`, `::test_lecturer_page_reopen_button_and_confirm`, `::test_projector_redraws_qr_after_reopen` | Close, then "▶ פתח רישום מחדש" + confirm; QR back on the projector; a phone checks in; its row says "נרשם אחרי סגירה" (M17b) |

### 4.2 Functional requirements, Features 2–5 (implemented)

Gemini and GitHub are always faked (`FakeGemini`, fake `get`/`post`), so no test uses the network. The foundation (`features/` loader, `ctx.report_sheets`, `is_checked_in`, `plugins.js`) is tested in `test_plugin_hooks.py`; the shared LLM helper in `test_llm.py`.

| FR | Automated tests (file::function) | Not automated → manual (§8) |
|---|---|---|
| **FR-20** Send a comment | `test_comments.py::test_add_strips_and_stores_raw_text`, `::test_length_rules`, `::test_300_chars_is_ok`, `::test_rate_limit_per_device_with_fake_clock`, `::test_failed_validation_does_not_start_rate_limit`, `::test_post_comment_ok`, `::test_post_unknown_lecture`, `::test_post_requires_checkin_of_same_name_and_device`, `::test_post_checked_in_to_other_lecture_only`, `::test_post_bad_length`, `::test_post_rate_limit_http`, `::test_post_rate_limit_resets_with_injected_clock`; `test_plugin_hooks.py::test_is_checked_in_needs_same_name_and_device` | Comment card on a real phone after check-in (M23) |
| **FR-21** Lecturer list / projector | `test_comments.py::test_list_newest_first_and_per_session`, `::test_answered_toggle_and_set`, `::test_projector_items_hide_anonymous_names_and_answered`, `::test_lecturer_list_needs_admin_key`, `::test_answered_endpoint`, `::test_projector_toggle_and_anonymous_hidden`, `::test_plugin_files`, `::test_plugins_listed_for_pages` | Live list and projector view in a browser (M23) `test_ux_batch.py` (per-lecture isolation, answered toggle, Excel keeps all) |
| **FR-22** Stored + Excel + signal | `test_comments.py::test_report_rows_and_signal_text`, `::test_report_has_comments_sheet`, `::test_lecture_signal_via_ctx`, `::test_feature_is_registered_with_a_signal`; `test_plugin_hooks.py::test_report_includes_extra_sheets_from_features` | — |
| **FR-23** Create poll | `test_polls.py::test_create_and_get_active`, `::test_create_validation`, `::test_five_options_allowed`, `::test_only_one_active_poll_per_lecture`, `::test_close_unknown_poll`, `::test_api_create_poll_and_active`, `::test_api_create_validation`, `::test_api_second_active_poll_409`, `::test_api_admin_key_required` | Poll card on the lecturer page (M24) |
| **FR-24** Vote | `test_polls.py::test_vote_rules`, `::test_api_vote_flow_and_results`, `::test_api_same_name_other_device_already_voted`, `::test_api_close_then_vote_409`, `::test_api_vote_unknown_poll_404` | Voting on real phones (M24) |
| **FR-25** Live results + Excel | `test_polls.py::test_results_counts_and_percent`, `::test_results_empty_poll_has_zero_percent`, `::test_signal_text`, `::test_report_has_polls_sheet`, `::test_report_without_polls_has_no_polls_sheet`, `::test_lecture_signals`, `::test_plugin_files_exist_and_safe`, `::test_plugin_pages_reference_their_endpoints`, `::test_plugins_listed_for_pages` | Result bars on the projector (M24) |
| **FR-26** Upload recording / transcript | `test_lecture_summary.py::test_classify_accepts`, `::test_classify_rejects`, `::test_clean_vtt_removes_header_numbers_timestamps_and_tags`, `::test_admin_required`, `::test_transcript_not_utf8_rejected`, `::test_transcript_too_big_rejected`, `::test_recording_over_limit_413_json_hebrew`, `::test_recording_above_global_15mb_allowed`, `::test_bad_type_and_missing_file`, `::test_request_bigger_than_route_limit_gives_own_413` | Real recording: tools report (62.0 s for ~30.6 MB) |
| **FR-27** Structured summary | `test_lecture_summary.py::test_normalize_fills_missing_keys_and_lists`, `::test_prompt_rules_and_signals`, `::test_transcript_summary_sends_text_and_normalizes`, `::test_recording_upload_active_generate_delete_order`, `::test_no_key_gives_llm_error`, `::test_llm_error_returns_502_hebrew`, `::test_signals_from_other_features_in_prompt`, `::test_transcript_upload_flow_vtt_cleaned_and_stored`, `::test_feature_registered`; `test_llm.py` (all) | Summary quality: tools report (real runs) |
| **FR-28** Download, privacy, Excel | `test_lecture_summary.py::test_recording_file_deleted_even_when_generate_fails_and_key_masked`, `::test_recording_failed_processing_still_deletes`, `::test_recording_poll_timeout_deletes`, `::test_recording_flow_via_http_and_nothing_written_to_disk`, `::test_db_stores_only_summary_not_source`, `::test_get_before_any_summary_is_null`, `::test_markdown_has_hebrew_headings`, `::test_markdown_download`, `::test_report_sheet`, `::test_plugin_file_uses_text_content_only`, `::test_plugin_listed_for_lecturer_page` | Real delete measured: DELETE 200, then GET 403 (tools report) |
| **FR-29** Assignments + submissions | `test_homework.py::test_repository_assignment_and_submission_roundtrip`, `::test_assignment_validation`, `::test_date_only_deadline_means_end_of_that_day`, `::test_create_and_list_assignments_needs_course_key`, `::test_assignments_are_isolated_between_courses`, `::test_create_assignment_validation_returns_400`, `::test_info_is_public_and_minimal`, `::test_submit_rules`, `::test_submit_after_deadline_is_closed`, `::test_resubmit_after_review_is_rejected`, `::test_pages_exist_and_use_text_content` | Submitting from a real phone (M26) `test_homework_v2.py` (types, deadline messages, PDF, close/delete, duplicate title) |
| **FR-30** Per-submission review | `test_homework.py::test_review_one_call_per_submission_plus_one_anonymized_ranking`, `::test_review_does_not_redo_reviewed_submissions_but_reranks`, `::test_unreadable_repo_is_marked_and_excluded_from_ranking`, `::test_review_with_llm_error_never_leaks_key`, `::test_review_with_no_submissions`, `::test_reviewer_uses_more_source_files_than_poc_default`; POC helpers: `test_homework_review_poc.py` | Review quality: tools report (real run, Repo A/B/C) |
| **FR-31** Ranking + visibility | `test_homework_privacy.py::test_student_sees_only_own_homework_data`, `test_homework.py::test_review_one_call_per_submission_plus_one_anonymized_ranking` (labels only, no names in prompts), `::test_mine_only_from_same_device_and_anonymized`, `::test_mine_before_submission_or_review`, `::test_report_sheet_for_course_lectures_only`, `::test_assignments_are_isolated_between_courses` | Student view on a phone (M26) `test_homework_v2.py::test_student_never_sees_exact_rank_and_tercile_only_from_5` |
| **FR-32** Accounts | `test_accounts.py::test_password_is_hashed_and_rules`, `::test_register_login_logout_and_cookie_flags` | Register + login on a phone over https, then logout (M30) |
| **FR-33** Login messages + lockout | `test_accounts.py::test_login_messages`, `::test_lockout_after_5_failures_for_one_minute`, `::test_lockout_message_through_the_api` | Wrong password 5 times → wait message |
| **FR-34** Lecturer code | `test_accounts.py::test_lecturer_code`, `::test_env_example_has_lecturer_code` | Sign up as lecturer with / without the code |
| **FR-35** Course ownership | `test_accounts.py::test_lecturer_sees_only_own_courses`, `::test_student_cannot_use_lecturer_endpoints`, `::test_old_key_links_still_work_and_first_lecturer_claims` | Two lecturer accounts in two browsers |
| **FR-36** Enrollment | `test_join_page.py::test_join_link_goes_to_the_join_page_not_scan`, `::test_logged_in_joins_and_already_member_is_told`, `test_accounts.py::test_enroll_and_check_in_with_account`, `::test_imported_roster_links_enrolled_student_with_same_name` | Scan the join QR with a phone |
| **FR-37** Check-in / homework with the account | `test_accounts.py::test_enroll_and_check_in_with_account`, `::test_guests_only_when_the_course_allows`, `::test_student_dashboard_and_homework_with_identity`, `::test_old_lecture_flow_without_login_unchanged` | Logged-in phone scans without picking a name |
| **FR-38** Role dashboards | `test_accounts.py::test_pages_and_redirects`, `::test_student_dashboard_and_homework_with_identity` | Student home on a phone |
| **FR-39** AI label | `test_accounts.py::test_ai_content_is_labelled` | Label visible under a summary / review |
| **FR-40** Demo seed | `test_accounts.py::test_seed_script_uses_only_invented_people` | `python tools/seed_demo.py` prints the logins |
| **FR-41** Password rules | `test_password_rules.py::test_password_rules`, `::test_good_passwords_and_demo_accounts_pass`, `::test_server_checks_rules_and_confirmation`, `::test_register_form_live_checklist_confirm_and_eye_buttons` | Type a password on the phone: the checklist ticks, 👁️ shows it |
| **FR-42** Isolation between lecturers | `test_lecturer_isolation.py::test_lecturer_a_does_not_see_b_in_the_list`, `::test_lecturer_a_gets_403_everywhere_in_b_course`, `::test_old_course_first_lecturer_becomes_owner_second_is_blocked`, `::test_student_sees_only_enrolled_courses`, `::test_lecturer_page_explains_ownership`, `test_accounts.py::test_lecturer_sees_only_own_courses` | Log in as `lecturer2@demo.local` in another browser: the course of `lecturer` is not listed (M28) |
| **FR-43** Navigation bar | `test_nav.py::test_every_page_has_the_bar`, `::test_home_link_first_on_every_page_and_projector_text`, `::test_bar_links_by_role_logout_menu_and_current_page`, `::test_student_logout_then_pages_send_to_login` | Phone: ☰ opens the links; logout as a student → login page |
| **FR-44** AI score for the lecturer only | `test_ai_score.py::test_score_for_lecturer_only`, `::test_prompts_ask_for_a_score`, `::test_ui_shows_score_only_on_the_lecturer_side` | Run a review: the lecturer sees "ציון מוצע", the student does not |
| **FR-45** One roster per course | `test_roster_link.py::test_roster_of_one_course_is_not_in_another`, `::test_lecture_without_course_keeps_the_global_file`, `::test_one_time_migration_copies_the_global_roster_to_existing_courses` | Two courses with different CSVs: each scan page shows its own names |
| **FR-46** Account ↔ roster name | `test_roster_link.py::test_claim_name_and_scan_with_the_linked_name`, `::test_double_claim_is_prevented_and_flagged`, `::test_not_in_list_waits_and_approval_links`, `::test_reject_pending`, `::test_auto_link_by_email`, `::test_course_without_list_builds_it_from_joins`, `::test_unlink_and_other_lecturer_cannot`, `::test_unlinked_student_cannot_check_in_yet`, `::test_screens_for_roster_and_links`, `test_reset_demo.py::test_reset_backs_up_then_seeds` | `student11@demo.local` joins and picks a name; the lecturer sees "🔗 מקושר" (M29) |
| **FR-47** Login to submit + safe next + capitals | `test_login_to_submit.py::test_info_says_login_is_needed_and_submit_is_refused`, `::test_page_shows_message_with_both_buttons_and_next`, `::test_next_allows_only_internal_paths`, `test_caps.py::test_register_mixed_case_login_lower_case`, `::test_fields_do_not_autocapitalize_and_caps_lock_warning`, `test_lockout.py::test_api_locks_right_password_too_and_other_ips_do_not_help` | iPhone: the email field does not start with a capital |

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
| NFR-10 Maintainability | `test_fr_coverage.py::test_headcount_service_is_abstract`, `test_fr_coverage.py::test_fr10_build_counter_factory_choice`; all API tests inject dependencies through `create_app(...)`; feature modules: `test_plugin_hooks.py::test_features_are_discovered_and_get_a_context`, `::test_plugins_endpoint_lists_page_scripts`. |
| NFR-11 Testability | The whole suite (651 tests): no sleeping (fake clock), no ML model (fake counter), no Gemini / GitHub (fake HTTP functions). |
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

| `Course` / `CourseRegistry` / `CourseSummary` (courses.py) | Create course, key check (constant time), link lecture → course, name validation; summary rows ✔ / total / percent; Excel "סיכום קורס" | `test_courses.py` (all) | Concurrent course creation not tested |
| `Comment` / `CommentError` / `CommentBoard` (comments.py) | Length 1–300, trim, rate limit per device (fake clock), newest first, answered toggle, projector hides anonymous + answered, Excel rows, signal text without names | `test_comments.py` (unit part) | — |
| `Poll` / `PollError` / `PollRepository` (polls.py) | Question/option validation (2–5), one active poll, one vote per device and per name, closed poll, results + percent, Excel rows, signal text | `test_polls.py` (unit part) | Parallel votes not tested under threads |
| `LectureSummarizer` / `SummaryStore` / `InputError` (lecture_summary.py) | Upload classification, VTT cleaning, prompt rules, normalize, Files API order and delete in every failure path, only the summary stored | `test_lecture_summary.py` | Real Gemini: tools report |
| `Assignment` / `Submission` / `HomeworkError` / `HomeworkRepository` / `HomeworkReviewer` (homework.py) | Validation, deadline, submission rules, review per submission, one anonymized ranking, unreadable repo, key never leaked, student view (thirds, no names) | `test_homework.py`, `test_homework_review_poc.py` | Real GitHub + Gemini: tools report |
| `LLMError` + `generate` / `generate_json` (llm.py) | Settings and JSON mode sent, key never in errors, missing key, bad JSON | `test_llm.py` | — |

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
- Browser JavaScript in `static/*.html` and `static/plugins/*.js` (camera scanning, QR drawing, polling, `localStorage`, plugin cards). Only syntax- and console-checked in headless Edge (§3); clicking through → manual §8.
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
| AC-1 All automated tests pass | `python -m pytest -q` | 651 passed, 0 xfailed (incl. the 27 original tests) |
| AC-2 1 tap (saved name) / ≤3 taps (first time) | Manual on a phone | TBD |
| AC-3 QR older than two periods rejected | `test_core.py::test_token_valid_now_and_in_grace_window` + manual | Automated: pass. Manual: TBD |
| AC-4 Report with Summary/Attendance/Flags, every roster student | `test_core.py::test_report_has_all_students_and_status`, `test_fr_coverage.py::test_fr14_report_filename_rtl_and_summary_fields` + open the file | Automated: pass. Manual: TBD |
| AC-5 Trust level + 0–100 score after headcount | `test_fr_coverage.py::test_fr9_status_fields_and_last_8_recent`, `test_api.py::test_full_lecture_flow` + manual | Automated: pass. Manual: pass – rehearsal: YELLOW with score 5/100 after the photo |
| AC-6 Second student from same phone rejected and in Flags sheet | `test_core.py::test_report_has_all_students_and_status`, `test_fr_coverage.py::test_fr7_both_duplicate_rules_return_409_and_flag` + manual | Automated: pass. Manual: pass – rehearsal: blocked, 1 suspicious attempt on the lecturer page and counted in the Summary sheet; Flags sheet: not checked – TBD |
| AC-7 Works on real phones over HTTPS | Manual §8 | Pass on Wi-Fi: S23 Ultra / Chrome (home + university Wi-Fi), iPhone 13 Pro / Safari (university Wi-Fi). Cellular data: failed (page did not open) |
| AC-8 Full flow in ≤10 minutes | Demo rehearsal | TBD |

## 8. Manual test checklist (demo)

Setup: `python app.py`, then `cloudflared tunnel --url http://localhost:5000`; open the `https://…trycloudflare.com` address. Results are filled in by the team after a real test. Projector layout checked with headless Edge screenshots at 1920x1080 and 1366x768 (big QR / split screen / registration closed, no overlap, no scrollbars) on 2026-11-30. Full rehearsal on the university Wi-Fi: 2026-11-30 (details in [conclusion.md](conclusion.md) §3.2).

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
| M17b | Reopen registration after closing; one more phone checks in; download the report | Confirm dialog; QR back on the projector; earlier check-ins kept; Summary has close/reopen times; the new row is marked "נרשם אחרי סגירה" (FR-17) | TBD |
| M18 | Download the report and open it in Excel | Three Hebrew sheets, right-to-left, colours, all students present/absent (FR-14, AC-4) | Summary sheet correct (104 roster, 2 scans, manual 2, GREEN, 1 suspicious attempt); Attendance sheet: not recorded – TBD; Flags sheet: not checked – TBD |
| M19 | Restart the server during a lecture | Lecturer page restores the open lecture; check-ins kept (NFR-12) | TBD |
| M20 | Full flow timed | ≤10 minutes (AC-8) | TBD |
| M21 | Backup: recorded video of the flow exists | Plays on the class computer | TBD |
| M22 | Create a course, open a lecture in it, open the course dashboard + course Excel | FR-16 | TBD |
| M22b | New look on laptop + phone (360 px): header "קורס: ... ▾", tabs הרצאה / מטלות / הקורס, no horizontal scroll, keyboard focus visible | A1–A5, B6 | TBD |
| M23 | Phone sends a comment (anonymous); lecturer list, "סמן כנענה", projector toggle | FR-20..FR-22 || Pass: iPhone / Safari on the university Wi-Fi – check-in and an anonymous comment worked (30/11/2026) |
| M24 | Open a poll; 2 phones vote; bars on lecturer + projector; close | FR-23..FR-25 | TBD |
| M25 | Upload a short transcript in the lecturer page; .md download | FR-26..FR-28 | TBD (API path passed in the smoke script) |
| M26 | Student submits on `/homework/<id>` from a phone; lecturer runs the review; student sees own result | FR-29..FR-31 | TBD (API path passed in the smoke script) |
| M27 | After check-in in course A (no assignments) on a phone that checked in to course B earlier: the card says "📝 מטלות פתוחות בקורס 'A'" + "אין מטלות פתוחות בקורס הזה" (never B's list, never closed assignments) | FR-29 | TBD (bug seen on iPhone 30/11, fixed in fix/homework-course-scope) |
| M28 | Two browsers: `lecturer@demo.local` and `lecturer2@demo.local` – each sees only their own course; opening the other's course link gives "אין הרשאה" | FR-42 | TBD |
| M29 | `student11@demo.local` joins the demo course with the code, picks the name; the lecturer sees "🔗 מקושר" and "11 מתוך 15 הצטרפו"; "ביטול קישור" asks first | FR-46 | TBD |
