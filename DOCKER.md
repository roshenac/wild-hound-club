# Running Wild Hound Club with Docker

One command starts the whole app on your Mac (Apple Silicon or Intel), and the same files run it on a Linux server.

| Service | What it is | Reachable at (development) |
|---|---|---|
| `frontend` | React app (Vite dev server, live reload) | http://localhost:3000 |
| `django` | The API (Django + gunicorn, reloads on save) | http://localhost:8000/api/ |
| `worker` | Celery worker: runs background jobs | internal |
| `beat` | Celery beat: starts scheduled jobs (account purge every 6 hours) | internal |
| `postgres` | PostgreSQL 17, data in the `pgdata` volume | internal only |
| `redis` | Redis 7 (job queue, shared rate limits) | internal only |
| `migrate` | One-off on every start: migrations, catalogue seed, static files | exits when done |

PostgreSQL and Redis never publish a port, in development or production. Only the other containers can reach them.
In development the published ports listen on `127.0.0.1` only, so other machines on your network can't reach them.

> **Migration status.** The Django API is being ported stage by stage. Until the last stage, the Docker stack serves
> only the parts already on Django: sign-in, settings, skills, About and files, My Account, dogs and photos, data
> export and account deletion, and admin members. Other screens show errors there. The full app keeps running in the
> workspace preview on the old API until the switch-over.

## First start (fresh Mac)
1. Install **Docker Desktop** (Apple Silicon or Intel, from docker.com) and start it. Compose v2.24 or newer is
   included.
2. Get the code and create your settings file:
   ```bash
   git clone <your repository URL> wild-hound-club && cd wild-hound-club
   cp .env.example .env
   ```
3. Open `.env` and set `ADMIN_EMAIL`. Local development defaults to a mock Authentik sign-in so you can continue
   testing without connecting to the server; it uses the admin email by default and still enforces registration
   approval for other addresses. Set `AUTHENTIK_MOCK=false` and fill the OIDC values to use the real Authentik server.
   The mock does not test password changes or recovery. Storage is a local volume. Authentik sends enrollment and recovery emails.
4. Start everything (the first build takes a few minutes):
   ```bash
   docker compose up --build
   ```
   Wait until `docker compose ps` shows every service as `healthy` (and `migrate` as `exited (0)`), then open
   http://localhost:3000.

## Everyday commands
```bash
docker compose up -d                 # start in the background
docker compose ps                    # status and health of every service
docker compose logs -f django        # follow one service's log (django, worker, beat, frontend, postgres, ...)
docker compose logs --tail 100       # recent logs of everything
docker compose stop                  # stop (keeps all data)
docker compose down                  # stop and remove containers (keeps data volumes)
docker compose up -d --build         # rebuild after changing requirements or package.json
```

Inspecting:
```bash
docker compose exec postgres psql -U wildhound wildhound              # database shell
docker compose exec redis redis-cli                                   # Redis shell
docker compose exec django python manage.py shell                     # Django shell
docker compose exec worker celery -A config inspect ping              # is the worker alive?
docker compose exec worker celery -A config inspect registered        # jobs it knows
docker compose exec django python manage.py purge_accounts --dry-run  # what the purge would remove
docker compose exec -e DJANGO_SETTINGS_MODULE=config.settings.test django pytest -c pytest-django.ini -q   # tests
```

Data:
```bash
docker compose exec -T postgres pg_dump -U wildhound -Fc wildhound > backup.dump              # back up
docker compose exec -T postgres pg_restore -U wildhound -d wildhound --clean < backup.dump    # restore
docker compose down -v      # RESET: deletes the database, uploaded files and Redis data
```

## Production on a Linux server
1. On the server: `cp .env.example .env` and fill in production values. `DJANGO_SECRET_KEY` (64 random
   characters), `DJANGO_ALLOWED_HOSTS` and a strong `POSTGRES_PASSWORD` are required, and the stack refuses to start
   without them. Also set:
   - `STORAGE_BACKEND=local` for the app's persistent Docker volume, or `s3` with a MinIO bucket you operate
   - Authentik discovery URL, client ID and secret, exact callback/logout URLs, and User settings/recovery URLs
   - Authentik API URL, API token, and enrollment flow UUID. The flow must include the invitation stage and collect the account details/password.
   - `APP_URL` and `CORS_ORIGINS` set to your domain
2. Start:
   ```bash
   docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
   ```
   This runs Django with production settings (HTTPS-only cookies, HSTS, strict hosts), and nginx serves the built React
   app and forwards `/api` to Django. Only nginx is published (port 80, or `WEB_PORT`). No source code is mounted.
3. In Authentik, create an OAuth2/OpenID Connect provider using the authorization-code grant, RS256 ID tokens, and
   `openid profile email` scopes. Use the provider-specific discovery URL (`https://auth.example.com/application/o/<slug>/.well-known/openid-configuration`), add
   `AUTHENTIK_REDIRECT_URI` as a strict redirect URI, and add `AUTHENTIK_LOGOUT_REDIRECT_URI` as an allowed post-logout URI.
   Ensure the ID token exposes `email_verified=true`; Authentik's default email mapping may return false until an
   email-verification flow/property mapping is configured. Set the Authentik brand's recovery flow and email delivery,
   and allow users to manage their password in the Authentik user settings interface.
4. Approve new registrations in the app. It creates a single-use Authentik invitation and asks Authentik to email it.
   The app blocks first sign-in until the request is approved. Existing member accounts link by verified email on first
   Authentik sign-in. Existing stored files need copying into the persistent app volume before switching storage.
5. Put HTTPS in front of nginx: Caddy, a host nginx with Let's Encrypt, or your load balancer. Forward
   `X-Forwarded-Proto` and set `RATE_LIMIT_PROXY_HOPS` to the number of trusted proxies that append to
   `X-Forwarded-For`.
5. The production `.env` stays on the server only. It is git-ignored, as are all `.env*` files except `.env.example`.

## Checked here (the workspace can't run Docker)
- **Compose files:** the official Docker Compose v2.39 checker passes the development and production configurations.
  - Production refuses to start without its secrets.
  - Only nginx is published in production; PostgreSQL and Redis are never published.
  - Development ports listen on `127.0.0.1` only.
- **Dockerfiles and the entrypoint:** hadolint (Dockerfiles) and shellcheck (the start-up script) report no problems.
- **Settings:** every variable the Compose files read is documented in `.env.example`, and no key or secret there has a
  value.
- **Celery:** a real worker and beat started against Redis. The worker answered a ping with the purge job registered.
  The job's tests pass, including the "never two runs at once" lock.
- **Automatic GitHub check:** `.github/workflows/docker.yml` runs on every push and pull request. It:
  - builds both images for Apple Silicon (arm64) and Intel (amd64)
  - starts the full stack and waits for every service to be healthy
  - checks each service answers and that PostgreSQL and Redis aren't published
  - queues a job through the worker
  - runs the Django tests inside the stack

## Still to test on your Mac
1. `docker compose up --build` completes, and `docker compose ps` shows every service healthy.
2. http://localhost:3000 loads. With the local Authentik mock, approve a registration request in the admin page before
   signing in with that email. The mock does not send enrollment invitations.
3. Live reload works: edit a React file and the page updates; edit a Django file and the API restarts. Docker Desktop
   file sharing can be slower for this on some Macs.
4. Upload a dog photo, then confirm it survives `docker compose down` and `docker compose up` (the `appdata` volume).
5. Request account deletion and confirm the in-app status is updated.
6. `docker compose exec worker celery -A config inspect ping` answers `pong`.
7. Back up and restore with the commands above.
8. The first build on Apple Silicon downloads arm64 images; check none falls back to slow emulation (`docker compose
   ps` shows no "platform" warning).
