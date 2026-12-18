FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY bhashadesk ./bhashadesk
ENV BACKEND=baseline
EXPOSE 8000
# Set BACKEND=anthropic and ANTHROPIC_API_KEY at run time to use Claude.
CMD ["uvicorn", "bhashadesk.api:app", "--host", "0.0.0.0", "--port", "8000"]
