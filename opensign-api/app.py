"""Honto OpenSign REST API (gateway).

OpenSign Community has no public API keys. This service exposes a small REST API protected by
X-API-Key and, internally, acts as the OpenSign user OS_USER through the same Parse cloud
functions the web app uses (getTemplate, savecontact, createdocumentfromapp, getsignedurl, declinedoc).

Email is disabled in this OpenSign, so documents are not emailed: the API returns each
signer's signing link for you to deliver.
"""
import base64
import hashlib
import hmac
import os
import threading
from urllib.parse import quote
from datetime import datetime, timezone
from typing import List, Literal, Optional

import httpx
from fastapi import Depends, FastAPI, HTTPException, Query, Security
from fastapi.security import APIKeyHeader
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, EmailStr, Field

OS_INTERNAL = os.environ["OS_INTERNAL"].rstrip("/")  # http://opensign-server:8080/app
OS_PUBLIC = os.environ["OS_PUBLIC"].rstrip("/")  # https://sign.honto.ai:8443
APP_ID = os.environ["OS_APP_ID"]
OS_USER = os.environ["OS_USER"]
OS_PASSWORD = os.environ["OS_PASSWORD"]
KEY_HASHES = [h.strip() for h in os.environ["API_KEY_SHA256"].split(",") if h.strip()]
PUBLIC_FILES = OS_PUBLIC + "/api/app/"  # public URL prefix of the Parse server

app = FastAPI(
    title="Honto OpenSign API",
    version="1.0",
    description=(
        "Create documents from OpenSign templates, get each signer's signing link, track signatures "
        "and download signed PDFs.\n\n"
        "Authentication: send the API key in the `X-API-Key` header.\n\n"
        "Email delivery is disabled on this OpenSign server: invitations are NOT emailed. "
        "Deliver each signer's `signing_url` yourself. With `send_in_order`, only the signer with "
        "`is_next: true` can sign now."),
    servers=[{"url": OS_PUBLIC, "description": "Honto OpenSign (production)"}],
    openapi_tags=[{"name": "templates", "description": "Reusable documents with signer roles"},
                  {"name": "documents", "description": "Signature requests created from templates"},
                  {"name": "system"}],
    docs_url="/api/v1/docs",
    openapi_url="/api/v1/openapi.json",
    redoc_url=None,
)


# --------------------------------------------------------------------------- auth
api_key_header = APIKeyHeader(name="X-API-Key", scheme_name="ApiKeyAuth", auto_error=False,
                              description="API key issued for the Honto OpenSign API")


def require_key(x_api_key: Optional[str] = Security(api_key_header)):
    if not x_api_key:
        raise HTTPException(401, "Missing X-API-Key header")
    h = hashlib.sha256(x_api_key.encode()).hexdigest()
    if not any(hmac.compare_digest(h, k) for k in KEY_HASHES):
        raise HTTPException(401, "Invalid API key")


# --------------------------------------------------------------------------- OpenSign client
class OpenSign:
    def __init__(self):
        self.http = httpx.Client(base_url=OS_INTERNAL, timeout=60)
        self.lock = threading.Lock()
        self.token = None
        self.me = None  # {"user": _User id, "ext": contracts_Users id, "tenant": partners_Tenant id}

    def _headers(self):
        h = {"X-Parse-Application-Id": APP_ID, "Content-Type": "application/json",
             # some cloud functions read the token and the public URL from these custom headers
             "public_url": OS_PUBLIC, "origin": OS_PUBLIC}
        if self.token:
            h["X-Parse-Session-Token"] = self.token
            h["sessiontoken"] = self.token
        return h

    def login(self):
        with self.lock:
            r = self.http.post("/login", json={"username": OS_USER, "password": OS_PASSWORD},
                               headers={"X-Parse-Application-Id": APP_ID})
            if r.status_code != 200:
                raise HTTPException(502, "OpenSign login failed for the integration user")
            self.token = r.json()["sessionToken"]
            uid = r.json()["objectId"]
            # contracts_Users is not readable through /classes (CLP): use the app's own function
            ext = self.http.post("/functions/getUserDetails", headers=self._headers(), json={}).json().get("result") or {}
            if not ext.get("objectId"):
                self.token = None
                raise HTTPException(502, "OpenSign: integration user has no profile")
            self.me = {"user": uid, "ext": ext["objectId"], "tenant": ext["TenantId"]["objectId"]}

    def call(self, method, path, retry=True, **kw):
        if not self.token:
            self.login()
        r = self.http.request(method, path, headers=self._headers(), **kw)
        if r.status_code in (400, 401, 403) and retry and '"code":209' in r.text.replace(" ", ""):
            self.token = None  # expired session: log in again once
            return self.call(method, path, retry=False, **kw)
        if r.status_code >= 400:
            try:
                msg = r.json().get("error") or r.text
            except ValueError:
                msg = r.text
            raise HTTPException(502 if r.status_code >= 500 else 400, f"OpenSign: {msg}")
        return r.json()

    def fn(self, name, params=None):
        res = self.call("POST", f"/functions/{name}", json=params or {}).get("result")
        if isinstance(res, dict) and res.get("error"):
            raise HTTPException(404 if "access" in res["error"] or "deleted" in res["error"] else 400,
                                f"OpenSign: {res['error']}")
        return res

    def query(self, cls, where, **params):
        import json
        return self.call("GET", f"/classes/{cls}", params={"where": json.dumps(where), **params})["results"]

    def ptr(self, cls, oid):
        return {"__type": "Pointer", "className": cls, "objectId": oid}


os_ = OpenSign()


# --------------------------------------------------------------------------- helpers
def roles_of(template):
    return [p for p in (template.get("Placeholders") or []) if p.get("Role") != "prefill"]


def signing_url(doc_id, email, contact_id):
    raw = f"{doc_id}/{email}/{contact_id}".encode()
    # standard base64 (the client decodes it with atob); '/' is escaped so it stays one path segment
    return f"{OS_PUBLIC}/login/{quote(base64.b64encode(raw).decode(), safe='+=')}"


def iso(v):
    if isinstance(v, dict):
        return v.get("iso")
    return v


def doc_view(d):
    """Normalized document status for API clients."""
    contacts = {s["objectId"]: s for s in (d.get("Signers") or []) if isinstance(s, dict)}
    trail = {}
    for a in d.get("AuditTrail") or []:
        cid = (a.get("UserPtr") or {}).get("objectId")
        if cid:
            trail[cid] = a
    signers, waiting_found = [], False
    for p in roles_of(d):
        cid = p.get("signerObjId") or (p.get("signerPtr") or {}).get("objectId")
        c = contacts.get(cid, {})
        a = trail.get(cid, {})
        email = c.get("Email") or p.get("email")
        if a.get("Activity") == "Signed":
            st = "signed"
        elif a.get("ViewedOn"):
            st = "viewed"
        else:
            st = "pending"
        s = {"role": p.get("Role"), "name": c.get("Name"), "email": email, "status": st,
             "viewed_at": a.get("ViewedOn"), "signed_at": a.get("SignedOn"),
             "signing_url": signing_url(d["objectId"], email, cid) if st != "signed" else None}
        if st != "signed" and not waiting_found:
            s["is_next"] = True  # next one expected to sign (relevant when send_in_order)
            waiting_found = True
        signers.append(s)
    exp = iso(d.get("ExpiryDate"))
    if d.get("IsDeclined"):
        status = "declined"
    elif d.get("IsCompleted"):
        status = "completed"
    elif exp and datetime.fromisoformat(exp.replace("Z", "+00:00")) < datetime.now(timezone.utc):
        status = "expired"
    else:
        status = "in_progress"
    return {
        "id": d["objectId"], "name": d.get("Name"), "status": status,
        "created_at": d.get("createdAt"), "expires_at": exp,
        "send_in_order": bool(d.get("SendinOrder")),
        "template_id": (d.get("TemplateId") or {}).get("objectId"),
        "signed_count": sum(1 for s in signers if s["status"] == "signed"), "signer_count": len(signers),
        "signers": signers,
        "declined_reason": d.get("DeclineReason") if d.get("IsDeclined") else None,
        "signed_pdf": f"/api/v1/documents/{d['objectId']}/signed.pdf" if d.get("SignedUrl") else None,
        "view_url": f"{OS_PUBLIC}/recipientSignPdf/{d['objectId']}",
    }


def get_doc(doc_id):
    r = os_.query("contracts_Document", {"objectId": doc_id, "CreatedBy": os_.ptr("_User", os_.me["user"]),
                                         "IsArchive": {"$ne": True}}, include="Signers", limit=1) \
        if os_.me else None
    if r is None:
        os_.login()
        return get_doc(doc_id)
    if not r:
        raise HTTPException(404, "Document not found")
    return r[0]


# --------------------------------------------------------------------------- models
class Signer(BaseModel):
    role: str = Field(..., description="Template role this person fills, e.g. 'client'")
    name: str
    email: EmailStr
    phone: Optional[str] = None


class NewDocument(BaseModel):
    template_id: str
    signers: List[Signer]
    name: Optional[str] = Field(None, description="Document title (defaults to the template name)")
    note: Optional[str] = None
    description: Optional[str] = None
    send_in_order: Optional[bool] = Field(None, description="Defaults to the template setting")
    expires_in_days: Optional[int] = Field(None, ge=1, le=365)
    redirect_url: Optional[str] = Field(None, description="Where the signer goes after signing")


class Revoke(BaseModel):
    reason: str = Field("Revoked by sender", description="Shown as the decline reason")


class TemplateSummary(BaseModel):
    id: str
    name: Optional[str] = None
    description: Optional[str] = None
    roles: List[str] = Field(..., description="Roles to fill in POST /documents, e.g. ['client', 'honto']")
    send_in_order: bool
    expires_in_days: Optional[int] = None


class TemplateRole(BaseModel):
    role: str
    fields: int = Field(..., description="Number of fields (signature, initials, date...) this role fills")


class TemplateDetail(BaseModel):
    id: str
    name: Optional[str] = None
    description: Optional[str] = None
    note: Optional[str] = None
    send_in_order: bool
    expires_in_days: Optional[int] = None
    roles: List[TemplateRole]


class SignerStatus(BaseModel):
    role: Optional[str] = None
    name: Optional[str] = None
    email: Optional[str] = None
    status: Literal["pending", "viewed", "signed"]
    viewed_at: Optional[str] = Field(None, description="ISO 8601")
    signed_at: Optional[str] = Field(None, description="ISO 8601")
    signing_url: Optional[str] = Field(None, description="Personal signing link (null once signed)")
    is_next: Optional[bool] = Field(None, description="True for the first signer who has not signed yet")


class Document(BaseModel):
    id: str
    name: Optional[str] = None
    status: Literal["in_progress", "completed", "declined", "expired"]
    created_at: Optional[str] = None
    expires_at: Optional[str] = None
    send_in_order: bool
    template_id: Optional[str] = None
    signed_count: int
    signer_count: int
    signers: List[SignerStatus]
    declined_reason: Optional[str] = None
    signed_pdf: Optional[str] = Field(None, description="Path of GET /documents/{id}/signed.pdf")
    view_url: str


class Health(BaseModel):
    ok: bool


class Error(BaseModel):
    detail: object


ERR = {401: {"model": Error, "description": "Missing or invalid API key"},
       502: {"model": Error, "description": "OpenSign error"}}
NOT_FOUND = {404: {"model": Error, "description": "Not found or not accessible"}}


# --------------------------------------------------------------------------- routes
@app.get("/api/v1/health", response_model=Health, tags=["system"], operation_id="health", summary="Health check (no key)")
def health():
    return {"ok": True}


@app.get("/api/v1/templates", dependencies=[Depends(require_key)], response_model=List[TemplateSummary],
         tags=["templates"], operation_id="listTemplates", summary="List available templates", responses=ERR)
def list_templates():
    """Templates the integration user can use: its own and those shared with its team."""
    res = os_.fn("getReport", {"reportId": "6TeaPr321t", "limit": 200, "skip": 0}) or []
    out = []
    for t in res:
        full = os_.fn("getTemplate", {"templateId": t["objectId"]})
        out.append({"id": t["objectId"], "name": t.get("Name"), "description": full.get("Description"),
                    "roles": [p.get("Role") for p in roles_of(full)],
                    "send_in_order": bool(full.get("SendinOrder")),
                    "expires_in_days": full.get("TimeToCompleteDays")})
    return out


@app.get("/api/v1/templates/{template_id}", dependencies=[Depends(require_key)], response_model=TemplateDetail,
         tags=["templates"], operation_id="getTemplate", summary="Get a template and its roles",
         responses={**ERR, **NOT_FOUND})
def get_template(template_id: str):
    t = os_.fn("getTemplate", {"templateId": template_id})
    return {"id": t["objectId"], "name": t.get("Name"), "description": t.get("Description"),
            "note": t.get("Note"), "send_in_order": bool(t.get("SendinOrder")),
            "expires_in_days": t.get("TimeToCompleteDays"),
            "roles": [{"role": p.get("Role"),
                       "fields": sum(len(x.get("pos") or []) for x in p.get("placeHolder") or [])}
                      for p in roles_of(t)]}


def contact_for(s: Signer):
    email = s.email.lower().strip()
    found = os_.query("contracts_Contactbook", {"CreatedBy": os_.ptr("_User", os_.me["user"]),
                                                "Email": email, "IsDeleted": {"$ne": True}}, limit=1)
    if found:
        return found[0]["objectId"], email
    params = {"name": s.name, "email": email, "tenantId": os_.me["tenant"]}
    if s.phone:
        params["phone"] = s.phone
    c = os_.fn("savecontact", params)
    return c["objectId"], email


@app.post("/api/v1/documents", status_code=201, dependencies=[Depends(require_key)], response_model=Document,
          tags=["documents"], operation_id="createDocument", summary="Create a document from a template",
          responses={**ERR, **NOT_FOUND, 422: {"model": Error, "description": "Signers do not match the template roles"}})
def create_document(body: NewDocument):
    """Create a document from a template and return the signing link for each signer."""
    if not os_.me:
        os_.login()
    t = os_.fn("getTemplate", {"templateId": body.template_id})
    roles = roles_of(t)
    by_role = {s.role: s for s in body.signers}
    missing = [p["Role"] for p in roles if p["Role"] not in by_role]
    extra = [r for r in by_role if r not in {p["Role"] for p in roles}]
    if missing or extra:
        raise HTTPException(422, {"error": "signers must match the template roles",
                                  "template_roles": [p["Role"] for p in roles],
                                  "missing": missing, "unknown": extra})
    placeholders, signers = [], []
    for p in roles:
        cid, email = contact_for(by_role[p["Role"]])
        q = dict(p)
        q.update({"signerPtr": os_.ptr("contracts_Contactbook", cid), "signerObjId": cid, "email": email})
        placeholders.append(q)
        signers.append(os_.ptr("contracts_Contactbook", cid))
    doc = {
        "Name": body.name or t.get("Name"), "URL": t["URL"], "SignedUrl": t["URL"],
        "Description": body.description if body.description is not None else t.get("Description"),
        "Note": body.note if body.note is not None else t.get("Note"),
        "TemplateId": os_.ptr("contracts_Template", t["objectId"]),
        "Placeholders": placeholders, "Signers": signers,
        "SignatureType": t.get("SignatureType"), "PenColors": t.get("PenColors"),
        "SendinOrder": t.get("SendinOrder", False) if body.send_in_order is None else body.send_in_order,
        "SendInOrderStrict": t.get("SendInOrderStrict", False),
        "IsEnableOTP": t.get("IsEnableOTP", False), "IsTourEnabled": t.get("IsTourEnabled", False),
        "AllowModifications": t.get("AllowModifications", False),
        "AutomaticReminders": False,  # email is disabled on this server
        "NotifyOnSignatures": t.get("NotifyOnSignatures", False),
        "TimeToCompleteDays": body.expires_in_days or t.get("TimeToCompleteDays") or 15,
        "RemindOnceInEvery": t.get("RemindOnceInEvery", 5),
        "SentToOthers": True,
        "DocSentAt": {"__type": "Date", "iso": datetime.now(timezone.utc).isoformat()},
    }
    if body.redirect_url:
        doc["RedirectUrl"] = body.redirect_url
    created = os_.fn("createdocumentfromapp", {"document": doc})
    return doc_view(get_doc(created["objectId"]))


@app.get("/api/v1/documents", dependencies=[Depends(require_key)], response_model=List[Document],
         tags=["documents"], operation_id="listDocuments", summary="List documents (newest first)", responses=ERR)
def list_documents(status: Optional[str] = Query(None, pattern="^(in_progress|completed|declined|expired)$"),
                   limit: int = Query(50, ge=1, le=200), skip: int = Query(0, ge=0)):
    """Documents created through this API, newest first."""
    if not os_.me:
        os_.login()
    where = {"CreatedBy": os_.ptr("_User", os_.me["user"]), "Type": {"$ne": "Folder"}, "IsArchive": {"$ne": True}}
    if status == "completed":
        where["IsCompleted"] = True
    elif status == "declined":
        where["IsDeclined"] = True
    elif status in ("in_progress", "expired"):
        where["IsCompleted"] = {"$ne": True}
        where["IsDeclined"] = {"$ne": True}
    docs = [doc_view(d) for d in os_.query("contracts_Document", where, include="Signers",
                                           order="-createdAt", limit=limit, skip=skip)]
    if status in ("in_progress", "expired"):
        docs = [d for d in docs if d["status"] == status]
    return docs


@app.get("/api/v1/documents/{doc_id}", dependencies=[Depends(require_key)], response_model=Document,
         tags=["documents"], operation_id="getDocument", summary="Get document and signer status",
         responses={**ERR, **NOT_FOUND})
def document_status(doc_id: str):
    """Status of the document and of each signer (pending / viewed / signed)."""
    return doc_view(get_doc(doc_id))


@app.get("/api/v1/documents/{doc_id}/signed.pdf", dependencies=[Depends(require_key)], response_class=StreamingResponse,
         tags=["documents"], operation_id="downloadSignedPdf", summary="Download the signed PDF",
         responses={200: {"content": {"application/pdf": {"schema": {"type": "string", "format": "binary"}}},
                          "description": "PDF file"}, **ERR, **NOT_FOUND})
def signed_pdf(doc_id: str):
    """Current PDF with the signatures collected so far (final once status is 'completed')."""
    d = get_doc(doc_id)
    if not d.get("SignedUrl"):
        raise HTTPException(404, "No PDF yet")
    url = os_.fn("getsignedurl", {"docId": doc_id, "url": d["SignedUrl"]})
    if url.startswith(PUBLIC_FILES):  # fetch inside the docker network, not via the internet
        url = OS_INTERNAL + "/" + url[len(PUBLIC_FILES):]
    r = os_.http.get(url, headers={"X-Parse-Application-Id": APP_ID})
    if r.status_code != 200:
        raise HTTPException(502, "Could not download the PDF from OpenSign")
    name = "".join(ch if ch.isalnum() or ch in "-_ " else "_" for ch in (d.get("Name") or doc_id)).strip()
    return StreamingResponse(iter([r.content]), media_type="application/pdf",
                             headers={"Content-Disposition": f'attachment; filename="{name}.pdf"'})


@app.post("/api/v1/documents/{doc_id}/revoke", dependencies=[Depends(require_key)], response_model=Document,
          tags=["documents"], operation_id="revokeDocument", summary="Cancel a document in progress",
          responses={**ERR, **NOT_FOUND, 409: {"model": Error, "description": "Already completed"}})
def revoke(doc_id: str, body: Revoke = Revoke()):
    """Cancel a document still in progress: its signing links stop working."""
    d = get_doc(doc_id)
    if d.get("IsCompleted"):
        raise HTTPException(409, "Document already completed")
    if not d.get("IsDeclined"):
        os_.fn("declinedoc", {"docId": doc_id, "reason": body.reason, "userId": os_.me["user"]})
    return doc_view(get_doc(doc_id))
