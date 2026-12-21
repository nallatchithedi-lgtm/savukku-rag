FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends curl nodejs \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY mvp.py find_solar.py entrypoint.sh ./
RUN mkdir -p /app/data

ENTRYPOINT ["/app/entrypoint.sh"]
CMD ["python", "mvp.py", "ask", "சோலார்"]
