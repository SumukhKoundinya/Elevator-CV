# Multi-stage build: compile the Vite/React app, then serve the static bundle with nginx.
FROM node:20-slim AS build
WORKDIR /app
COPY package.json ./
RUN npm install
COPY . .
# VITE_CLOUD_API_URL is baked in at build time (Vite env vars are compile-time).
ARG VITE_CLOUD_API_URL=http://localhost:9000
ENV VITE_CLOUD_API_URL=$VITE_CLOUD_API_URL
RUN npm run build

FROM nginx:alpine
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
