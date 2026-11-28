FROM node:20-alpine

WORKDIR /app

# Dependencies first, so a source edit does not reinstall node_modules.
COPY package.json ./
RUN npm install --no-audit --no-fund

COPY . .

EXPOSE 5173
CMD ["npm", "run", "dev"]
