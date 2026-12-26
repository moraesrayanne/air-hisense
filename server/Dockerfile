FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 AIR_DB=/data/air.db
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY air ./air

RUN useradd --uid 10001 --no-create-home air && mkdir /data && chown air /data
USER air

ENTRYPOINT ["python", "-m", "air"]
CMD ["collect"]
