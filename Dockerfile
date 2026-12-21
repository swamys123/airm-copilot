FROM python:3.12-slim

WORKDIR /app
COPY . /app

RUN pip install --no-cache-dir uv && uv sync --locked --all-groups

EXPOSE 8000 8501
