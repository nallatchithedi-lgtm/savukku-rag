#!/bin/sh
set -e
mkdir -p /app/data

if [ ! -f /app/data/savukku.db ] && [ -n "$HF_DATASET_URL" ]; then
  echo "Downloading savukku.db from Hugging Face..."
  if [ -n "$HF_TOKEN" ]; then
    curl -L -H "Authorization: Bearer $HF_TOKEN" "$HF_DATASET_URL/savukku.db" -o /app/data/savukku.db
    curl -L -H "Authorization: Bearer $HF_TOKEN" "$HF_DATASET_URL/archive.txt" -o /app/data/archive.txt || true
  else
    curl -L "$HF_DATASET_URL/savukku.db" -o /app/data/savukku.db
    curl -L "$HF_DATASET_URL/archive.txt" -o /app/data/archive.txt || true
  fi
fi

exec "$@"
