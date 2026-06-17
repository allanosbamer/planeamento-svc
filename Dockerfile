FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY parser.py app.py ./
EXPOSE 8000
# gunicorn para producción (2 workers); para depurar: CMD ["python","app.py"]
CMD ["gunicorn","-b","0.0.0.0:8000","-w","2","--timeout","120","app:app"]
