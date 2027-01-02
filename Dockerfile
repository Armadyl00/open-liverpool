# The website, with a page for every area and ward: plain files behind nginx, running as an ordinary user.
FROM python:3.13-slim AS pages
WORKDIR /app
COPY pipeline/pages.py pipeline/places.py pipeline/notices.py pipeline/periods.py pipeline/periods.json pipeline/
COPY LICENSE DATA-LICENCES.md ./
COPY site site
ARG SITE_URL=
RUN SITE_URL="$SITE_URL" python pipeline/pages.py

FROM nginxinc/nginx-unprivileged:stable-alpine AS web
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=pages /app/dist/web /usr/share/nginx/html

# Only for rebuilding the data.
FROM python:3.13-slim AS data
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libexpat1 && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir shapely==2.2.0 numpy==2.6.0 osmium==4.4.0 requests==2.34.2
CMD ["sh", "-c", "python pipeline/fetch.py && python pipeline/build.py && python pipeline/facts.py && python pipeline/about.py && python pipeline/council.py; code=$?; chown -R --reference=. raw site/data; exit $code"]
