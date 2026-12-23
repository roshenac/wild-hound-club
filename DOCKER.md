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
