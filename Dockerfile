FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
# Build-time static collection uses a disposable key; runtime must receive its own SECRET_KEY.
# Never create or apply database migrations inside an image build.
RUN SECRET_KEY=build-only-not-for-runtime DEBUG=False python manage.py collectstatic --no-input

EXPOSE 8000
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000"]
