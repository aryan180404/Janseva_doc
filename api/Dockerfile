FROM python:3.14-slim

# A font with Devanagari and Latin letters, for PDFs in all three languages.
RUN apt-get update && apt-get install -y --no-install-recommends fonts-lohit-deva && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app

RUN useradd --create-home janseva && mkdir -p /app/data && chown janseva /app/data
USER janseva

ENV PDF_FONT_PATH=/usr/share/fonts/truetype/lohit-devanagari/Lohit-Devanagari.ttf
EXPOSE 8000
# Hosts such as Render choose the port.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]