FROM node:24-bookworm-slim AS frontend-build
WORKDIR /frontend
RUN npm install -g pnpm@11.25.0
COPY frontend/package.json frontend/pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile --ignore-scripts
COPY frontend/index.html frontend/vite.config.js ./
COPY frontend/src/ src/
RUN pnpm build

FROM python:3.12-slim-bookworm
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 \
    CYBERSENTINEL_HOSTED=1 CYBERSENTINEL_DATA_DIR=/app/provenance \
    CYBERSENTINEL_PRIVATE_DIR=/var/data/cybersentinel
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.hosted.txt ./
RUN pip install --no-cache-dir -r requirements.hosted.txt
COPY app.py access.py engine.py scan_api.py scanner.py reports.py phone.py connector_guard.py experiments.py ./
COPY templates/ templates/
COPY static/ static/
COPY --from=frontend-build /static/react/ static/react/
COPY artifacts/model.joblib artifacts/metrics.json artifacts/evaluation.json artifacts/
COPY provenance/ provenance/
COPY research/results/ research/results/
RUN mkdir -p /var/data/cybersentinel
EXPOSE 10000
CMD ["python", "app.py"]
