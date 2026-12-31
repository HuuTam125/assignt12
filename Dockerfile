FROM python:3.12-slim

# Print logs immediately (no buffering) so they stream into the job logs.
ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Install dependencies first: this layer is cached until requirements.txt changes.
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY *.py ./

# Runs one sync and exits (0 = success, 1 = fatal error).
CMD ["python", "main.py"]
