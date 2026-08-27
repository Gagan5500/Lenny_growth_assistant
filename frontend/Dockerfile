FROM node:20-slim
WORKDIR /app
COPY . .
RUN npm install -g serve@14
EXPOSE 3000
CMD ["serve", "-s", ".", "-l", "3000"]
