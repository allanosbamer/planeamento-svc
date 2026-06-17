"""
Microservicio: recibe el PDF de planeamento y devuelve el HTML revisable.
POST /generate   (multipart 'file'  o  cuerpo binario application/pdf)
  query opcional ?name=NOMBRE.pdf  -> usado para la etiqueta de semana
GET  /health
"""
import os, re
from flask import Flask, request, Response, abort
from parser import pdf_to_html

app = Flask(__name__)
TOKEN = os.environ.get("API_TOKEN")  # opcional: protege el endpoint

@app.get("/health")
def health():
    return "ok", 200

@app.post("/generate")
def generate():
    if TOKEN and request.headers.get("X-Token") != TOKEN:
        abort(401)
    name = request.args.get("name", "")
    if "file" in request.files:            # multipart
        f = request.files["file"]
        data = f.read()
        name = name or f.filename or ""
    else:                                   # cuerpo binario
        data = request.get_data()
    if not data:
        abort(400, "PDF vacío")
    safe = re.sub(r'[^A-Za-z0-9._-]', '_', name) or "planeamento"
    out_name = "planeamento_" + safe.replace(".pdf", "").replace(".PDF", "") + ".html"
    html_doc = pdf_to_html(data, src_name=name)
    return Response(
        html_doc, mimetype="text/html; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{out_name}"'})

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000)
