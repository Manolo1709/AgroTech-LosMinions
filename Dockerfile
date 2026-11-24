FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
RUN apt-get update && apt-get install -y --no-install-recommends curl unzip ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .
# Descarga de antemano las dependencias del frontend para arrancar más rápido.
RUN reflex init || true

ENV AGRO_DATABASE_URL=sqlite:////data/agrotech.db
RUN mkdir -p /data
VOLUME /data
EXPOSE 3000

CMD ["reflex", "run", "--env", "prod", "--single-port", "--backend-host", "0.0.0.0"]
