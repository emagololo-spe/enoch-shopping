FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

# Pillow is temporarily pinned to an upstream security-fix commit. Build its
# wheel with the required JPEG and zlib development headers.
RUN apt-get update \
    && apt-get install --yes --no-install-recommends libjpeg-dev zlib1g-dev \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
# Build-time static collection uses a disposable key; runtime must receive its own SECRET_KEY.
# Never create or apply database migrations inside an image build.
RUN SECRET_KEY=build-only-not-for-runtime DEBUG=False ETG_STATIC_BUILD=True python manage.py collectstatic --no-input

EXPOSE 8000
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000"]
