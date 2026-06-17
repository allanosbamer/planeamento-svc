# Automatización: PDF de planeamento -> HTML -> correo (n8n self-hosted)

## 1. Despliega el microservicio (al lado de n8n)
Copia la carpeta `planeamento_service/` junto a tu `docker-compose.yml`.
Añade el servicio del fichero `docker-compose.snippet.yml` a tu compose y levanta:

    docker compose up -d --build planeamento-svc

Comprueba que responde (desde el host de Docker):

    curl http://localhost:8000/health     # -> ok   (si expones el puerto; no es necesario)

n8n lo alcanza por la red interna en **http://planeamento-svc:8000** (mismo compose/red).

## 2. Importa el flujo en n8n
Menú → Import from File → `n8n_workflow.json`. Luego ajusta:

1. **Credencial de Outlook** (Microsoft Outlook OAuth2) en los 3 nodos de Outlook.
2. **"Es el PLANEAMENTO?"**: cambia el criterio si el asunto no contiene "PLANEAMENTO"
   (puedes filtrar por remitente: `{{ $json.from.emailAddress.address }}` contiene el correo de fábrica).
3. **Descargar adjunto**: deja `Download Attachments = true`. El binario sale como `attachment_0`
   (si el correo trae varios adjuntos, ajusta el índice o filtra por nombre `.pdf`).
4. **Generar HTML**: ya apunta a `http://planeamento-svc:8000/generate` y manda el binario;
   la respuesta vuelve como fichero en el campo `data`.
5. **Enviar correo**: pon el/los destinatario(s) en `toRecipients`. El HTML va **adjunto**
   (Outlook estropea el CSS si se manda como cuerpo).

Activa el workflow. Cada correo nuevo con el PDF generará y enviará el HTML solo.

## Notas
- El parser detecta la semana del nombre del PDF (p.ej. SEMANA_25_15-19_JUNHO).
- Si proteges el servicio con `API_TOKEN`, añade en el nodo HTTP una cabecera `X-Token`.
- Mismo patrón sirve luego para enviarlo a **Teams** (nodo Microsoft Teams en vez del de correo).
