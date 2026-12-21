# Data retention and deletion rules (Django app)

These rules apply to the Django API from Stage 2 onwards. Where they differ from the FastAPI app, the difference is
deliberate: the old platform storage could not erase objects, so FastAPI only hid them.

## While the account is active
| Data | When it goes | How |
|---|---|---|
| Profile photo | When the member replaces or removes it | Erased from storage immediately |
| Dog photo | When the member replaces it | The old file is hidden and erased immediately; its file record is marked `purged` |
| A dog and everything about it | When the owner deletes the dog | The dog's photos are erased; the database deletes its medical card, practice logs, progress, points, bookings and pod places (ON DELETE CASCADE) |
| A file whose erase failed (storage down) | Next purge run | The file is hidden at once (`is_deleted`) and the erase is retried by `purge_accounts` until it succeeds |

Only the owner can delete a dog or change its photo. Admins can view and correct any dog, but cannot delete it.

## Account deletion (member's own request)
1. **Request.** The member types DELETE in My Account. The account is hidden at once: every API call except My Account,
   Restore and Download my data is refused. The member leaves their training pods; restoring does not rejoin them.
   The only admin cannot delete their account until someone else is an admin.
2. **Grace period: 30 days.** Nothing is erased. The member can restore the account at any time.
3. **Purge** (`python manage.py purge_accounts`, every 6 hours, idempotent):
   - The member row is locked, so a restore can't happen halfway through. A member restored in the meantime is skipped.
   - **Every stored file is erased first:** the profile photo, dog photos, practice-log and pod media, and pack chat
     photos. If any erase fails, *nothing* is deleted and the member is retried on the next run.
   - The sign-in account at Clerk is deleted. A failure is logged for manual follow-up and doesn't block the purge.
   - The member row is deleted, and the database removes everything linked to the member or their dogs: dogs,
     training, points, rewards, pods, packs, chat messages, reviews, favourites, notifications, guide tools (medical
     card, emergency plan, packing list) and contact messages. Their file records are deleted too.
   - **Kept:** payments and shop orders stay as financial records with no member attached (the member link is cleared).
     Admin-uploaded site files stay; the uploader link is cleared.
   - A `deletion_log` row records the date and number of dogs (no personal data).

The automated test `test_purge_removes_all_personal_data_and_keeps_financial_records` checks every table that links to
a member or a dog, and fails if any row still points at the purged member.

## Data export (GDPR access request)
`GET /api/me/export` (the Download my data button) returns 24 sections: the profile, dogs, bookings, unlocks, points,
reward claims, practice logs, stage progress, passes, achievements, shop orders, payments, guide tools, pack profile,
messages and walks, pod memberships, check-ins and messages, reviews, favourites and notifications. It contains only
the requesting member's data and still works while deletion is pending. Internal payment-processing fields
(`fulfil_*`) are left out.

## Payments and shop orders (owner decision: six-year review point)
- Payments and orders are financial records. They are kept with no member attached once the account is purged.
- **After 6 years** (counted from the later of the purchase and any refund), personal details are anonymised. This
  runs in every purge run (`apps/commerce/retention.py`).
  - **Removed:** the member and dog links, the Stripe customer id, the dog's name in descriptions ("Reliable recalls
    for Bramble" becomes "Reliable recalls"), and the order's customer name, email, delivery address and note.
  - **Kept:** amounts, currency, dates, status, refund facts, Stripe payment and subscription ids (needed to
    reconcile with Stripe and the accounts), and the product lines.
- **Exceptions (legal holds)** cover a dispute, a legal claim or an accountant's request.
  - Place one with `python manage.py retention_hold <stripe session id> --reason "chargeback dispute"`.
  - The hold is stored on the payment, with its reason and date, and also covers the matching order.
  - Lift it with `--release`; the record is then anonymised at the next run.
- Six years is the default review point. Confirm it with your accountant against the current HMRC and legal
  requirements.

## Waiting-list and contact entries (owner decision)
At purge, entries made with the member's email but not linked to the account are deleted: waiting-list sign-ups,
and contact messages sent before signing up or while signed out (matching on either email field, ignoring case).
Messages sent while signed in are removed with the account. There is no documented reason to keep any of them once
the account is gone. Rate-limit records (`waitlist_attempts`: an IP address and a time) can't be linked to a person
and are not touched.

## Deletion audit
Every purge writes a `deletion_log` row (date, number of dogs) and a log line
`purge audit: deletion_log=<id> dogs=… files_erased=… waitlist_entries=… contact_messages_unlinked=… contact_messages_linked=…`.
Both hold counts only, never names or emails. The audit counts live in the log because the database structure stays
identical to today's until the switch-over. After the switch, these counts can get their own columns in
`deletion_log`.

## Data export (owner decision: ZIP with photos)
**Download my data** now gives a ZIP: `data.json` (the same content as before), `photos/profile.<ext>`,
`photos/dogs/<name>-<id>.<ext>` and a `README.txt`. A photo that can't be read is listed in the README rather than
failing the download. While the app is still on the old API, the button falls back to the JSON file.
