FROM python:3.12-slim
WORKDIR /workspace
COPY environment/ ./environment/
COPY solution/ ./solution/
ENV PYTHONDONTWRITEBYTECODE=1
CMD ["python3", "-c", "import sys; sys.path.insert(0, 'environment'); from app.service import Service; print('saas lab ready')"]
