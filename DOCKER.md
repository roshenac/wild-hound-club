# Wild Hound Club image

The root Dockerfile builds the combined frontend, Django, worker and scheduler image. Production Compose configuration and secrets belong in the separate server deployment repository.

GitHub Actions builds and checks the image on pushes and pull requests. Pushes to the default branch publish to Docker Hub using the `DOCKERHUB_USERNAME` and `DOCKERHUB_TOKEN` repository secrets.
