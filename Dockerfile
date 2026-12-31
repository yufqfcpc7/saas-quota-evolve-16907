FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/workspace/environment
WORKDIR /workspace
COPY requirements.lock /workspace/requirements.lock
RUN pip install --no-cache-dir -r requirements.lock
COPY environment/app/ /workspace/environment/app/
COPY db/init/ /workspace/db/init/
COPY fixtures/ /workspace/fixtures/
COPY instruction.md /workspace/instruction.md
RUN python3 -B -c "import pg8000.dbapi, redis; from app.service import Service; print(Service().health().body['status'])"
USER nobody
EXPOSE 8080
CMD ["python3", "-B", "-m", "app", "serve"]
