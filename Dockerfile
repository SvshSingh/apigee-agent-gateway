FROM python:3.12-slim
WORKDIR /app
COPY requirements-services.txt .
RUN pip install --no-cache-dir -r requirements-services.txt
COPY services services
USER 10001
ENV PYTHONDONTWRITEBYTECODE=1
CMD ["uvicorn", "services.fleet:app", "--host", "0.0.0.0", "--port", "8000"]
