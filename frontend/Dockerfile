# Сборка сайта и раздача через nginx. Node на компьютере не нужен.
FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json .npmrc ./
RUN npm ci --no-audit --no-fund
COPY . .
# 1 — демо без сервера (данные в браузере); 0 — запросы на /api к бэкенду
ARG VITE_API_MOCK=1
ARG VITE_BOT_USERNAME=
ENV VITE_API_MOCK=$VITE_API_MOCK VITE_BOT_USERNAME=$VITE_BOT_USERNAME
RUN npm run build

FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
