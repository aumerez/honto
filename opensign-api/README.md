# Honto OpenSign REST API

`https://sign.honto.ai:8443/api/v1` · interactive docs: `/api/v1/docs` · OpenAPI 3.1 spec: `/api/v1/openapi.json` (copy in [`../opensign-openapi.json`](../opensign-openapi.json))

OpenSign Community has no API keys of its own. This service (container `opensign-api`, 127.0.0.1:8190)
exposes a REST API protected by `X-API-Key` and, internally, acts as the OpenSign user **api@honto.ai**
(Editor, Honto organization) through the same functions the web app uses.

- **Key:** kept outside the repo (`~/opensign/CREDENCIALES-api.txt` on the server). Only its SHA-256 hash is stored in `.env` (see `.env.example`). Rotate it with `./rotate-key.sh`.
- **Email is disabled** in OpenSign (`SMTP_ENABLE=false`): the API does not send invitations,
  it returns each signer's `signing_url` for you to deliver (email, WhatsApp…).
- **Templates:** the API uses templates shared with the "All Users" team (or created by api@honto.ai).
  To make a template available: in OpenSign → Templates → edit → "Share with team" → All Users.

## Endpoints

| Method | Route | Purpose |
|---|---|---|
| GET | `/templates` | available templates and their roles |
| GET | `/templates/{id}` | a template's roles and number of fields |
| POST | `/documents` | create a document from a template → signing links |
| GET | `/documents?status=in_progress\|completed\|declined\|expired` | list (newest first) |
| GET | `/documents/{id}` | status of the document and each signer (pending/viewed/signed) |
| GET | `/documents/{id}/signed.pdf` | PDF with the signatures collected so far |
| POST | `/documents/{id}/revoke` | cancel (the links stop working) |

## Example

```bash
K=hos_...   # your key
curl -s -H "X-API-Key: $K" https://sign.honto.ai:8443/api/v1/templates

curl -s -X POST -H "X-API-Key: $K" -H 'Content-Type: application/json' \
  https://sign.honto.ai:8443/api/v1/documents -d '{
  "template_id": "<template_id from GET /templates>",
  "name": "NDA - Planta Farma Norte",
  "signers": [
    {"role": "client", "name": "Client Signer", "email": "client@example.com"},
    {"role": "honto",  "name": "Honto Signer", "email": "signer@honto.ai"}
  ]}'
# -> {"id": "...", "status": "in_progress", "signers": [{"role":"client","signing_url":"https://sign.honto.ai:8443/login/...","is_next":true}, ...]}

curl -s -H "X-API-Key: $K" https://sign.honto.ai:8443/api/v1/documents/<id>
curl -s -H "X-API-Key: $K" -o signed.pdf https://sign.honto.ai:8443/api/v1/documents/<id>/signed.pdf
```

With `send_in_order` (the NDA's default), the next one to sign is the signer with `"is_next": true`.

## Operations
- `docker compose up -d --build` (in this folder) after changing `app.py`.
- Logs: `docker logs opensign-api`.
- Caddy route: `handle /api/v1/*` in the sign.honto.ai block of the shared Caddyfile (copy in `../Caddyfile.sign.honto.ai`).
