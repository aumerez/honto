FROM python:3.12-slim
RUN pip install --no-cache-dir "fastapi==0.115.*" "uvicorn==0.32.*" "httpx==0.27.*" "pydantic[email]==2.*"
WORKDIR /app
COPY app.py .
USER nobody
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
