# Web app image (F-04): Node 22 + the packages pinned in package-lock.json.
# Build context is apps/web (see deploy/docker-compose.yml, service web).
# The code itself is mounted at run time, so editing a page needs no rebuild.
FROM node:22-slim

ENV NEXT_TELEMETRY_DISABLED=1

WORKDIR /app

# install packages first, so editing code does not trigger a reinstall
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund

CMD ["npm", "run", "dev"]
