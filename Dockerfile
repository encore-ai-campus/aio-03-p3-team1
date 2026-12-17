# 화면 이미지: React를 빌드한 뒤 결과 파일만 Nginx에 담는다.
FROM node:22-slim AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
# "/"는 화면과 같은 주소로 API를 부른다는 뜻이다. 비우면 데모 모드로 빌드된다.
ENV VITE_API_BASE_URL=/
RUN npm test && npm run build

FROM nginx:1.30.8-alpine
# 컨테이너가 켜질 때 ${WEB_VERSION}만 실제 값으로 바뀐다.
ENV WEB_VERSION=local NGINX_ENVSUBST_FILTER=^WEB_VERSION$
COPY nginx.conf /etc/nginx/templates/default.conf.template
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 8080
