FROM node:26.15.1-bookworm-slim AS build
WORKDIR /workspace
COPY sdk/package.json sdk/package-lock.json ./sdk/
RUN npm --prefix sdk ci --no-audit --no-fund
COPY demo/package.json demo/package-lock.json ./demo/
RUN npm --prefix demo ci --no-audit --no-fund

COPY sdk/tsconfig.json sdk/tsup.config.ts ./sdk/
COPY sdk/src ./sdk/src
RUN npm --prefix sdk run build
COPY demo/index.html demo/tsconfig.json demo/vite.config.mjs ./demo/
COPY demo/server ./demo/server
COPY demo/src ./demo/src
RUN npm --prefix demo run build \
    && npm --prefix demo prune --omit=dev --no-audit --no-fund \
    && rm -rf /workspace/demo/node_modules/@chatbot-platform/sdk

FROM node:26.15.1-bookworm-slim
WORKDIR /srv/demo
COPY --from=build /workspace/demo/node_modules ./node_modules
COPY --from=build /workspace/demo/dist ./dist
COPY demo/vite.config.mjs ./
COPY demo/server ./server
USER node
# Load the ES module directly so Vite does not write config files under node_modules.
CMD ["node", "node_modules/vite/bin/vite.js", "preview", "--host", "0.0.0.0", "--configLoader", "native"]
