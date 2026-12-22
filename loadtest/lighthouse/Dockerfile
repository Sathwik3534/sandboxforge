# Reproducible Lighthouse runner (Debian Chromium + Lighthouse 12).
#   docker build -t sf-lighthouse loadtest/lighthouse
#   docker run --rm --network sandboxforge_default -v "$PWD/loadtest/results:/out" \
#     sf-lighthouse http://localhost:3000/ --output-path=/out/lighthouse-landing.json
# Chrome maps localhost to the compose services, so pages reach the API as they do for a real visitor.
FROM node:22-slim
RUN apt-get update && apt-get install -y --no-install-recommends chromium && rm -rf /var/lib/apt/lists/* \
 && npm install -g lighthouse@12.8.2
ENV CHROME_PATH=/usr/bin/chromium
ENTRYPOINT ["lighthouse", "--quiet", "--chrome-flags=--headless=new --no-sandbox --disable-gpu --disable-dev-shm-usage --host-resolver-rules=\"MAP localhost:3000 frontend:3000,MAP localhost:8000 api:8000\"", \
            "--only-categories=performance,accessibility,best-practices,seo", "--output=json", "--max-wait-for-load=30000"]
