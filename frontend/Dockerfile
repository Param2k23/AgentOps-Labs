FROM node:20-alpine

WORKDIR /app

COPY package*.json ./
RUN npm ci
ARG NEXT_PUBLIC_API_BASE_URL

COPY . ./

RUN npm run build

CMD ["npm", "run", "start"]
