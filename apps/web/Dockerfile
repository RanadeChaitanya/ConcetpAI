# Development image: runs the Vite dev server.
FROM node:24-slim
RUN npm install -g pnpm@12.30.1
WORKDIR /srv
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
COPY apps/web/package.json apps/web/
RUN pnpm install --frozen-lockfile
COPY apps/web apps/web
CMD ["pnpm", "--filter", "web", "dev"]
