# Reproducible Lighthouse runner (Debian Chromium + Lighthouse 12).
#   docker build -t sf-lighthouse loadtest/lighthouse
#   docker run --rm --add-host=host.docker.internal:host-gateway -v "$PWD/loadtest/results:/out" \
#     sf-lighthouse http://host.docker.internal:3000/ --output-path=/out/lighthouse-landing.json
FROM node:22-slim
RUN apt-get update && apt-get install -y --no-install-recommends chromium && rm -rf /var/lib/apt/lists/* \
 && npm install -g lighthouse@12.8.2
ENV CHROME_PATH=/usr/bin/chromium
ENTRYPOINT ["lighthouse", "--quiet", "--chrome-flags=--headless=new --no-sandbox --disable-gpu --disable-dev-shm-usage", \
            "--only-categories=performance,accessibility,best-practices,seo", "--output=json", "--max-wait-for-load=30000"]
