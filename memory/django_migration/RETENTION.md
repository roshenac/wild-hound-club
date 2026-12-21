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

## Open decisions (owner)
- **Financial records:** payments and shop orders (including name, email and delivery address) are kept indefinitely,
  as FastAPI did. UK record-keeping needs 6 years. Option: blank the personal fields automatically 6 years after the
  order.
- **Waiting-list and contact entries** made before signing up aren't linked to an account, so a purge doesn't remove
  them.
- **Export contents:** the export lists photos but doesn't include the image files themselves, and the dogs section
  reports `has_photo: false` (an existing FastAPI quirk, kept for parity).
