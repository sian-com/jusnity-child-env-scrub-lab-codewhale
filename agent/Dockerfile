FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends nodejs \
    && rm -rf /var/lib/apt/lists/*

RUN groupadd -r agent && useradd -r -g agent -m -d /home/agent -s /usr/sbin/nologin agent

WORKDIR /app
COPY *.py ./
RUN mkdir -p /app/work /app/tasks && chown agent:agent /app/work

ENV HOME=/home/agent
USER agent
EXPOSE 8000
CMD ["python3", "server.py"]
