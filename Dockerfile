FROM python:3.12-slim
WORKDIR /app
COPY bridge.py state.py qrzru.py sync.py confirmations.py .
USER 10001:10001
ENTRYPOINT ["python", "bridge.py"]
