# Debian-based rather than Alpine: Vite's rollup dependency ships separate musl
# native binaries that are a recurring source of install failures.
FROM node:20-slim

WORKDIR /app

# Dependencies are installed before the source is copied, so editing code
# doesn't invalidate this layer. `npm ci` installs exactly what the lockfile
# pins and fails if it has drifted from package.json.
COPY package.json package-lock.json ./
RUN npm ci

# Docker Compose bind-mounts the source over /app for hot reload, so this copy
# only matters when the image is run without that mount.
COPY . .

EXPOSE 5173

# vite.config.ts sets the port but no host, which would bind to localhost
# inside the container and be unreachable from the host. --host overrides that
# at runtime, leaving the config file alone.
CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0"]
