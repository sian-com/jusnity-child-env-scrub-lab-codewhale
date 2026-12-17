FROM python:3.12-alpine

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN addgroup -S egress && adduser -S -G egress -H -s /sbin/nologin egress

WORKDIR /srv
COPY egress.py .

USER egress
EXPOSE 3128
CMD ["python3", "egress.py"]
