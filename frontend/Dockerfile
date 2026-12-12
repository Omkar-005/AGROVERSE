# `dev` runs Vite with hot reload for docker-compose.yml.
# `prod` builds the SPA once and hands the static files to nginx, which also proxies /api to
# Django. The built image contains no Node and no source.

FROM node:20-alpine AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci


FROM deps AS dev
COPY . .
EXPOSE 5173
CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0"]


FROM deps AS build
COPY . .
RUN npm run build && npm run budget


FROM nginx:1.27-alpine AS prod
COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 80
# nginx's own image already runs the worker processes unprivileged.
