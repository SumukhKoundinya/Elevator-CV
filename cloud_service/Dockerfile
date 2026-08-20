# Cloud backend: FastAPI + SQLite only. Deliberately does NOT install
# torch/opencv/ultralytics - the cloud never runs computer vision, it only
# stores anonymous aggregate snapshots pushed from edge devices.
FROM python:3.11-slim

WORKDIR /app

COPY cloud_service/requirements.txt ./cloud_service/requirements.txt
RUN pip install --no-cache-dir -r cloud_service/requirements.txt

COPY cloud_service ./cloud_service

EXPOSE 9000
CMD ["uvicorn", "cloud_service.app:app", "--host", "0.0.0.0", "--port", "9000"]
