FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# libpq        -> psycopg
# libmagic1    -> python-magic content sniffing on uploads
# graphviz     -> `dot`, renders the generated ER diagram (no pygraphviz build needed)
# pango/cairo  -> WeasyPrint, the quotation PDF
RUN apt-get update && apt-get install -y --no-install-recommends \
        libpq5 \
        libmagic1 \
        graphviz \
        libpango-1.0-0 libpangoft2-1.0-0 libcairo2 libffi8 \
        fonts-dejavu-core \
        curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt requirements-dev.txt ./
RUN pip install --no-cache-dir -r requirements-dev.txt

COPY . .

RUN chmod +x /app/entrypoint.sh
ENTRYPOINT ["/app/entrypoint.sh"]
CMD ["api"]
