# Wild Hound Club web app. Targets:
#   dev   Vite dev server with hot reload (docker compose up)
#   prod  the built site served by nginx, which also forwards /api to Django (docker-compose.prod.yml)
# Multi-architecture: node:22-alpine and nginx:alpine run on linux/arm64 (Apple Silicon) and linux/amd64.
FROM node:22-alpine AS deps
WORKDIR /app
COPY package.json yarn.lock ./
RUN yarn install --frozen-lockfile --network-timeout 600000 && yarn cache clean

FROM deps AS dev
COPY . .
ENV DISABLE_VISUAL_EDITS=true \
    DISABLE_EMERGENT_OVERLAY=true
EXPOSE 3000
CMD ["yarn", "dev", "--host", "0.0.0.0", "--port", "3000"]

FROM deps AS build
COPY . .
ENV DISABLE_VISUAL_EDITS=true \
    DISABLE_EMERGENT_OVERLAY=true
RUN yarn build

FROM nginx:1.27-alpine AS prod
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
HEALTHCHECK --interval=15s --timeout=5s --retries=5 CMD wget -q -O /dev/null http://127.0.0.1/ || exit 1
