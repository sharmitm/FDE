# Build context MUST be the assignment root (FDE/Assignment_1_Live_Translate)
# so the provided widget can be copied into the image and served at /widget.js.
#
#   fly deploy --config backend/gateway-node/fly.toml \
#              --dockerfile backend/gateway-node/Dockerfile
#   (run from the assignment root)
FROM node:20-slim

WORKDIR /app

COPY backend/gateway-node/package*.json ./
RUN npm install --omit=dev

COPY backend/gateway-node/ ./
# Bundle the (unmodified) widget so /widget.js works in the deployed gateway
COPY widget/ ./widget/
ENV WIDGET_PATH=/app/widget/translation-widget.js

EXPOSE 8787

CMD ["node", "server.js"]
