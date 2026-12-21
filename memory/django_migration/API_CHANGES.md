# Intentional API behaviour changes (vs. the FastAPI app)

Each change is covered by a test. Where the change is in shared code, FastAPI gets it too, so the side-by-side
checks stay identical and rollback keeps the same behaviour.

| Change | Before | Now | Where | Test |
|---|---|---|---|---|
| Blank dog names | `"   "` accepted, saved as an empty name | 422, `"Value error, Please enter your dog's name"` (add and edit) | `models/core.py` DogIn (both APIs) | `test_blank_dog_names_are_refused` |
| `has_photo` in the data export | always `false` | `true` when the dog has a photo | `routers/me.py` + `apps/accounts/export.py` | `test_export_reports_photos_and_zip_contains_them` |
| Validation errors with a custom message | Django: 500 (FastAPI was already correct) | 422 with FastAPI's exact shape | `apps/core/api.py` `jsonable` | `test_malformed_requests_never_cause_server_errors` (every Django endpoint with a body, 8 malformed bodies each) |
| Data export as ZIP | JSON only | New `GET /api/me/export/archive`: ZIP with data.json and photos. The JSON endpoint is unchanged. | Django only; the React button falls back to JSON on FastAPI | `test_export_reports_photos_and_zip_contains_them` |
| Removed or replaced photos | hidden, kept in storage | erased from storage | Django only | Stage 2 photo tests, live R2 test |
| Account purge | files hidden and kept; waiting-list and contact entries kept | files erased; matching waiting-list and contact entries deleted; audit line | Django only | Stage 2 purge tests, `test_purge_removes_waitlist_and_contact_entries_by_email` |
| Six-year anonymisation | none | personal fields of old payments and orders anonymised, with legal holds | Django only | `test_six_year_anonymisation_with_holds` |

## Stage 3
- No API contract changes. Front-end only: the dog's points badge now refreshes after a practice session is saved,
  edited or deleted (it previously showed the old total until the page was reloaded).
- Docker only: uploads up to 55 MB pass the bundled nginx (was 20 MB, which refused 50 MB training videos).
