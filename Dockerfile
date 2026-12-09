FROM python:3.12-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 libfontconfig1 fonts-dejavu-core && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir 'cryptography>=43,<50' 'PyMuPDF>=1.24,<2' 'weasyprint>=62,<70'
RUN useradd -u 10001 -m exam && mkdir -p /app /data && chmod 711 /data
WORKDIR /app
COPY railway_start.py /app/railway_start.py
ENV HOST=0.0.0.0 PORT=8137 EXAM_DATA_DIR=/data/exam-state
EXPOSE 8137
CMD ["python","/app/railway_start.py"]
