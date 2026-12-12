# ============================================================
# Backend – Node.js / Express
# Multi-stage build: dev stage for local Docker Compose,
# production stage for a lean deployable image.
# ============================================================

# ---- Stage 1: Development ----
FROM node:20-alpine AS development

WORKDIR /app

# Install dependencies first (cached layer)
COPY package*.json ./
RUN npm ci

# Copy source
COPY . .

EXPOSE 3000

# nodemon for hot-reload in development
CMD ["npm", "run", "dev"]


# ---- Stage 2: Production ----
FROM node:20-alpine AS production

# Non-root user for security
RUN addgroup -S appgroup && adduser -S appuser -G appgroup

WORKDIR /app

# Install only production dependencies
COPY package*.json ./
RUN npm ci --omit=dev && npm cache clean --force

# Copy source
COPY . .

# Switch to non-root user
USER appuser

EXPOSE 3000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD wget -qO- http://localhost:3000/health || exit 1

CMD ["node", "src/index.js"]
