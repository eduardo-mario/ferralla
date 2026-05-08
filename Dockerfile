FROM python:3.14-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1-mesa-glx libglib2.0-0 \
    poppler-utils \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    fastapi uvicorn python-multipart aiofiles \
    ezdxf weasyprint \
    camelot-py pdfplumber

COPY . .

EXPOSE 8000

CMD ["uvicorn", "ferralla.api:app", "--host", "0.0.0.0", "--port", "8000"]
