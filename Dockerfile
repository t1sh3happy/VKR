FROM python:3.11-slim

WORKDIR /app

# Системные зависимости
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libcairo2 \
    libpango-1.0-0 \
    libpangocairo-1.0-0 \
    libgdk-pixbuf-xlib-2.0-0 \
    libffi-dev \
    shared-mime-info \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Зависимости Python
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Исходный код
COPY . .

# Загрузка NLTK-ресурсов при сборке (автономность — NFR-4.2)
RUN python -c "\
import nltk; \
nltk.download('punkt', quiet=True); \
nltk.download('stopwords', quiet=True); \
nltk.download('punkt_tab', quiet=True)"

# Загрузка ruBERT-tiny2 при сборке (NFR-4.2)
RUN python -c "\
from transformers import pipeline; \
pipeline('text-classification', \
    model='cointegrated/rubert-tiny2-cedr-emotion-detection')" \
    || echo "WARNING: ruBERT download failed, will retry at runtime"

# Директории для данных
RUN mkdir -p data/db data/logs

EXPOSE 8000

CMD ["python", "main.py"]
