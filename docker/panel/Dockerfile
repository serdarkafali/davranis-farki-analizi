FROM python:3.12-slim
RUN pip install --no-cache-dir fastapi==0.115.0 uvicorn==0.30.6 sqlalchemy==2.0.35 "psycopg[binary]==3.2.3"
COPY panel.py /app/panel.py
WORKDIR /app
EXPOSE 8000
CMD ["uvicorn", "panel:app", "--host", "0.0.0.0", "--port", "8000"]
