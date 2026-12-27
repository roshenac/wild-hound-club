# Wild Hound Club

Self-hosted membership and dog-training app. The browser app and Django API ship together in one Docker image; PostgreSQL and Redis are supplied by the server's Compose stack.

## Project layout

- `frontend/` — React, TypeScript and Vite app. Pages live in `src/pages`, reusable UI in `src/components`, and API/session helpers in `src/lib`.
- `backend/apps/` — Django feature areas. Each area owns its API views and tests.
- `backend/apps/data/models/` — PostgreSQL models. Schema changes belong in `backend/apps/data/migrations/`.
- `backend/models/` — API request and response schemas shared by Django views.
- `backend/config/` — Django settings, URL composition, ASGI/WSGI setup and Celery configuration.
- `Dockerfile` — builds the frontend and backend into the combined production image.

Keep API paths and response schemas aligned when changing a backend endpoint. Add or update focused tests in the owning feature's `tests/` directory.

## Deployment and checks

- See [DOCKER.md](DOCKER.md) for image publishing, Compose configuration and server deployment.
- Pull requests and pushes run the [Docker workflow](.github/workflows/docker.yml), which builds the image, starts the app with PostgreSQL and Redis, and runs the Django test suite.
- The [security workflow](.github/workflows/security.yml) runs frontend regression checks and scans the frontend and production image for vulnerabilities.

The production image contains the frontend build and the Django app. It does not contain application data or the server's environment values.
