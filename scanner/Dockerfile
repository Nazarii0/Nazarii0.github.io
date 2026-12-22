FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY arb ./arb
RUN useradd -u 10001 app && mkdir data && chown app data
USER app
ENV ARB_HOST=0.0.0.0 PYTHONUNBUFFERED=1
CMD ["python", "-m", "arb"]
