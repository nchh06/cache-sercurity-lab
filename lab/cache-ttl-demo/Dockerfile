FROM python:3.12-slim-bookworm
WORKDIR /demo
RUN pip install --no-cache-dir redis==5.2.1
COPY app.py smoke.py ./
USER 65534:65534
CMD ["python", "app.py"]
