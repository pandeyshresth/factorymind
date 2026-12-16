FROM node:20-alpine
WORKDIR /web
COPY package*.json ./
RUN npm ci
COPY . .
EXPOSE 5173
# Dev server with /api proxy to the API container (production: `npm run build` + any static host)
CMD ["npx", "vite", "--host", "0.0.0.0", "--port", "5173"]
