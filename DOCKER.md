# Wild Hound Club image

The root Dockerfile builds the combined frontend, Django, worker and scheduler image. Production Compose configuration and secrets belong in the separate server deployment repository.

GitHub Actions builds and checks the image on pushes and pull requests. Pushes to the default branch publish to Docker Hub using the `DOCKERHUB_USERNAME` and `DOCKERHUB_TOKEN` repository secrets.

## Member administration

In **Admin dashboard → Members**, select **Manage** beside an account. Billing and account access have separate statuses.

### Configure once

1. In Authentik, create a dedicated service account and role for member administration. Grant the role view and change permissions on the individual Wild Hound users it should manage. Grant delete only for permanent removal. For password resets, grant reset user password for the relevant users and view access to the Wild Hound email stage. Follow [Authentik’s object permission instructions](https://docs.goauthentik.io/users-sources/access-control/manage_permissions/). Avoid global user management rights on a shared instance. Verify permissions for new users as well as existing ones.
2. In the server environment, set `AUTHENTIK_MEMBER_API_TOKEN` to the service account API token. If omitted, Wild Hound uses `AUTHENTIK_API_TOKEN`. Keep the invitation token separate when using a dedicated account. Set `AUTHENTIK_API_URL` to the club Authentik HTTPS origin, for example `https://auth.wildhound.club`. Recreate the app container after environment changes.
3. For password emails, select a recovery flow for the club brand and configure SMTP and a recovery template on the email stage. Set `AUTHENTIK_RECOVERY_EMAIL_STAGE` to its UUID or allow lookup by the exact name `wildhound-email`. Success means Authentik accepted the request. Check delivery separately.
4. Test with a disposable approved club account that has signed in at least once. Confirm suspension, failed access with the old session, reinstatement and fresh sign-in. Check that the service account cannot manage unrelated users.

### Account safeguards

Wild Hound requires an approved registration, a local sign-in and a linked Authentik subject matching the user's UID or UUID. The external account must be under `users/external/wildhound` and belong only to `wildhound-members`, with no direct roles or superuser access. Older accounts directly under `users/external` need individual review before moving them into the club folder. Confirm they are exclusive to Wild Hound. Never move shared identities just to pass the check.

Suspension blocks Wild Hound first. If Authentik cannot confirm the change, fix the displayed issue and choose **Retry suspension**. **Lift local block** leaves Authentik unchanged. If a request timed out and the directory user is already disabled or missing, verify the directory state manually before taking further action.

Suspension leaves Stripe billing running. Resolve outstanding subscriptions before permanent deletion. Deletion requires a confirmed suspension and typing **DELETE**. It removes the Authentik identity first, then immediately purges local data including dogs, files and registration requests. Financial records remain. **Retry cleanup** repeats only local removal. Member-requested deletions retain their existing grace period.

## Security releases 1 and 2

### Before deploying

1. Review the dependency and container scan results. The security workflow runs separately from publishing. A successful Docker build alone does not mean the security checks passed.
2. Confirm that the app has a private, persistent, writable volume mounted at `/data`. Restrict host access to the app account and trusted backup operators. Avoid world-writable mounts.
3. Stop old app processes, including workers, before upgrading. Back up PostgreSQL and the full volume, including hidden files. Verify the backups in isolation. Protect old backups as they may contain plaintext medical and emergency details.
4. Start the new combined image with the same database and volume. Allow time for migration `data.0007_private_fields` to encrypt existing medical cards and emergency plans. Avoid mixed old and new app versions during the change.
5. The combined image creates `/data/.member-key` once with mode 0600. Immediately save a separate encrypted backup of the key, apart from the database backup. Test restoring both together in isolation. Never paste the key into tickets or logs. Losing the key makes these records unrecoverable.
6. Verify a previously saved card, an emergency plan, a new photo upload and the read-only account access history in Django admin. Confirm that the scheduled account purge runs to remove audit events older than 90 days.

The default combined deployment needs no extra environment variables. For other deployments, set `MEMBER_KEY_FILE` to a persistent private path with an existing parent directory or supply a dedicated Fernet key via `MEMBER_DATA_KEY` from a secret manager before migration. Use the same key for every process. The environment key takes precedence. Changing it does not rotate existing records. On a key error, stop and restore the matching key.

### Rollback

Keep writes stopped. Before starting an older image, restore the matching pre-upgrade database and volume together. This loses subsequent writes. To retain later edits on this schema, rehearse reversing the migration on a backup first. With the new image, matching key and all services stopped, `docker compose run --rm --no-deps wildhound python manage.py migrate data 0006` decrypts the fields and drops the audit table. Save any required audit history securely first. Never run the old app against encrypted columns.

### Privacy changes

New photo uploads are decoded and re-encoded without embedded metadata. Existing files and videos are unchanged. Medical cards and emergency plans require a connection to load. The updated service worker clears older Wild Hound caches when it activates on each device. Account access events contain internal identifiers, timestamps, actions and results. The app no longer collects free-text suspension reasons. Check reverse proxy logging separately because it sits outside the image.

## Release 3 deployment checks

* Back up the database and persistent app volume before upgrading. The combined entrypoint applies migration `0009_deletion_scope`. Existing deletion requests retain local-only scope. Review those separately for outstanding Stripe billing or a remaining Authentik login.
* Review old pending and denied applications before enabling the updated scheduled worker. The account purge deletes pending requests 90 days after creation and denied requests 90 days after review, excluding rows with an invitation ID. Approved requests remain until account removal. This cleanup applies to existing rows too.
* Check that the Stripe key can retrieve Checkout Sessions and Subscriptions. Keep subscription updates and deletions and Checkout completion and expiry webhooks enabled. Verify cancellation is enabled in the billing portal. Deletion never cancels or refunds a subscription. A plan scheduled to end remains protected until it ends. Reconcile stale local billing status against Stripe if the webhook was missed. For a suspended member, resolve billing through the operator before admin removal.
* With a test member, request a data download after more than ten minutes. Complete Authentik sign-in, then click Download again. Check that the signed ID token includes a recent numeric `auth_time` and the same subject. Missing or stale proof blocks export and deletion. Never share the token. Check this with the actual provider before rollout.
* For automatic removal, the Authentik subject must match the UID or UUID of a unique non-privileged external user in `users/external/wildhound` with only the `wildhound-members` group. The service account needs view and delete access to those specific accounts. A user in the generic `users/external` folder will need administrator review. Do not expand directory permissions to bypass the check.
* New linked member requests check the identity at scheduling and again after 30 days. A restore before cleanup cancels both steps. The worker retries deferred removals. Monitor worker logs for "Scheduled deletion deferred" and "purge: deferred". If Authentik accepted a deletion but the response was lost, reconcile manually before retrying. A missing or ambiguous directory result cannot authorise deletion.
* Before publishing the legal pages, verify the legal identity of the trader, trading name and postal address in `frontend/src/pages/Legal.tsx`. Check the contact mailbox, processors, backup retention, provider permissions and privacy complaint procedure against your actual setup.

## Critical update after Release 3

### Before the image change

* Take a restorable backup and check the existing admin sign-in. With the current deployment you can count eligible linked admins without printing any personal details or tokens.

```sh
docker compose exec -T wildhound python manage.py shell -c 'from apps.data.models import User, AuthentikIdentity; print(User.objects.filter(role="admin",access_state="active",deletion_scheduled_for=None,user_id__in=AuthentikIdentity.objects.filter(user__is_active=True).values("user__username")).count())'
```

* If that count is zero on an existing installation, resolve the missing account link before upgrading. Confirm the member, Django and Authentik email addresses agree. Existing linked admins keep their stored role and need no new variable. Migration 0010 records the verified issuer on their first successful matching sign-in. Keep discovery pointed at the existing trusted issuer. Changed emails, changed issuers, changed subjects and unlinked legacy users need operator review.
* Only for provisioning a **new** initial admin, temporarily set both `ADMIN_EMAIL` and `ADMIN_AUTHENTIK_SUBJECT` to the verified email and the exact OIDC subject from that provider. Remove the subject variable and recreate the app after provisioning. Never paste ID tokens into tickets or chat. For additional admins, use the role control in Wild Hound. Both promotion and demotion end existing Wild Hound sessions.
* Require MFA for privileged accounts in Authentik. Confirm the email scope only asserts verification for addresses actually verified by the provider. Review direct application bindings for every other application on the shared directory. Use an external club test account to confirm unrelated services deny access. Confirm `auth_time` during admin reauthentication before relying on role, member and invitation controls.
* Rotate any exposed database credential in PostgreSQL and the app secret store together. Back up first, arrange a maintenance window, update the actual database role using a secure password prompt, then recreate every client with the new secret. Changing Compose variables alone does not rotate an existing database password.

### Checkout and notices

* Deploy both UI and API together. Check the exact APP_URL including scheme and port. Reopen old browser tabs. Checkout rejects outdated terms, unexpected amounts and currency, and an incorrect monthly schedule. Test with mocked payments before release. Never initiate a live charge as a deployment check.
* Check the wording and prices against the actual business, cancellation process, delivery and returns arrangements. The legal pages are drafts. Verify the trading entity, address and contact inbox, and review obligations for mixed memberships, third-party emergency contacts and community features before launch.
* New paid checkouts store the terms version, timestamp and relevant access request in the transaction. The buyer can save a copy at payment success or through My Account. Configure email below and monitor cooling-off and refund requests separately. Existing orders have no retroactive consent.

## Automatic purchase email

The combined image uses its own SMTP credentials. Authentik invitation settings do not configure this sender. Configure these values privately in the deployment environment. Leave the feature disabled until the sending address and SMTP service are ready.

```dotenv
WH_RECEIPTS_ENABLED=false
WH_SMTP_HOST=
WH_SMTP_PORT=587
WH_SMTP_SECURITY=starttls
WH_SMTP_USER=
WH_SMTP_PASSWORD=
WH_SMTP_FROM=
```

Use the SMTP server and credentials issued by your provider and an authorised sender mailbox. Use `ssl` with port 465 for implicit TLS if required. Plaintext connections are disabled. After entering the values, set `WH_RECEIPTS_ENABLED=true` and recreate the app. Invalid settings prevent startup. No mail is sent for checkouts opened while disabled or before this update.

Run `docker compose exec -T wildhound python manage.py check_launch` after deployment. It checks local configuration only, with no external requests. Confirm actual delivery with a controlled order and provider logs. Verify sender, recipient, total, exact consent wording and attached terms. The one-minute worker handles newly paid Stripe checkouts, including ones where the customer closed the payment page. It does not send subscription renewal invoices, admin shortcuts or free bookings. Keep Stripe renewal receipts configured separately.

Check Django Admin → Payment transactions for attempts, next due time and SMTP acceptance time. Retries follow delays of 1, 5, 15, 60, 180, 360 and 720 minutes. An unsent item with eight attempts and no due time requires manual investigation. Check the provider delivery history before resending. SMTP acceptance does not guarantee inbox delivery. Duplicate webhooks do not reset the queue. An interrupted send can still be delivered twice if the provider accepted it immediately before a process crash. Use the stable order reference to reconcile.

Keep archived text versions in `backend/apps/commerce/contracts`. When changing the terms, add the new version to CONTRACTS and update the matching frontend and checkout versions together. The supplied wording remains subject to business and legal review.

## Automatic Wild Hound member invitations

Member approval creates a single-use invitation in Authentik, then the Wild Hound app sends the enrollment link using its own SMTP configuration. Authentik still handles enrollment and password setup. This keeps Wild Hound invitation email separate from the global Authentik email settings used by other Authentik services. Put these values in the server's app environment, not in the image or source repository:

```dotenv
WH_AUTHENTIK_INVITATIONS_ENABLED=true
AUTHENTIK_ENROLLMENT_URL=https://auth.wildhound.club/if/flow/wildhound-member-enrollment/
WH_SMTP_HOST=outbound.mailhop.org
WH_SMTP_PORT=465
WH_SMTP_SECURITY=ssl
WH_SMTP_USER=wildhoundclub
WH_SMTP_PASSWORD=
WH_SMTP_FROM=noreply@wildhound.club
```

Enter the SMTP password privately on the server. Keep `WH_RECEIPTS_ENABLED=false` if purchase emails should stay disabled; invitation email uses the same SMTP settings but has its own enable flag. The sender address must be an authorised, verified sender for the DuoCircle service. Recreate the Wild Hound app after setting these values. Approval and Resend invitation send a fresh link automatically; existing Authentik accounts are added to `wildhound-members` without an invitation email. Check the app logs and DuoCircle delivery history if an invitation email fails. SMTP acceptance does not guarantee inbox delivery.

## Public self-service signup

The Join the pack page redirects to a separate, public Authentik enrollment flow when signups are open. Configure this additional server environment value after creating that flow:

```dotenv
AUTHENTIK_PUBLIC_ENROLLMENT_URL=https://auth.wildhound.club/if/flow/wildhound-public-enrollment/
```

Keep `AUTHENTIK_ENROLLMENT_URL` for the existing admin invitation flow. In the public Authentik flow, collect first name, last name, email and password; run the CAP CAPTCHA stage; create the Authentik user and add it to the `wildhound-members` group; then send email verification and activate the account only after the user follows the confirmation link. Finish with User Login and redirect to `/api/auth/login?reauth=1&redirect_url=%2F` on `https://wildhound.club`. Authentik must return `email_verified=true` in the OIDC ID token. The app checks the verified email and members-group membership before creating the local member account. The app's signup open/closed setting controls whether the Join the pack redirect is available.

## Phone alerts for registration requests

Wild Hound uses standard Web Push for administrator registration alerts. iPhone users must add `https://wildhound.club` to the Home Screen, open that Home Screen app, sign in as an administrator, and tap **Get phone alerts** in **Admin → New sign-ups**. iOS asks for notification permission. The separate App Store wrapper does not itself subscribe to web push.

Create one long-lived VAPID key pair on the server. Keep the private key in the existing persistent `/data` volume and do not put its contents in the repository or paste them into chat:

```sh
openssl ecparam -name prime256v1 -genkey -noout -out /docker/wildhound/appdata/webpush-vapid-private.pem
chmod 600 /docker/wildhound/appdata/webpush-vapid-private.pem
openssl ec -in /docker/wildhound/appdata/webpush-vapid-private.pem -pubout -outform DER 2>/dev/null | tail -c 65 | openssl base64 -A | tr '+/' '-_' | tr -d '='
```

Put the final command's output into `WH_WEBPUSH_PUBLIC_KEY`. In the Wild Hound app environment set `WH_WEBPUSH_PRIVATE_KEY=/data/webpush-vapid-private.pem` and `WH_WEBPUSH_SUBJECT=mailto:noreply@wildhound.club`. The subject must be a `mailto:` address or HTTPS URL. Recreate the app container after setting these values, deploy the image, then enable alerts on the iPhone Home Screen app. Subscriptions and their encryption keys are encrypted in the app database. A push contains no applicant name or email and opens the Wild Hound admin page. Only newly created pending requests trigger an alert; repeat submissions do not. Push delivery failures do not stop registration.
