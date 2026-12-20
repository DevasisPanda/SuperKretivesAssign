"""Single-origin HTTP entry point for Rolewise."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException
from starlette.requests import ClientDisconnect

from .ai import Adapter, InvalidEvidence, ProviderError, UnsupportedDraft
from .documents import Document, prepare
from .posting import compose
from .review import review
from .schemas import ApprovedRole, DraftRequest, PostingRequest, ScreenResponse

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "app" / "static"
SAMPLES = ROOT / "demo-data"
MIB = 1024 * 1024
MAX_REQUEST = 11 * MIB
MAX_JSON = 64 * 1024
LOG = logging.getLogger("rolewise")
load_dotenv(ROOT / ".env", override=False)


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(code)
        self.status, self.code, self.message = status, code, message


def error_response(status, code, message):
    headers = {"Retry-After": "60"} if status == 429 else None
    return JSONResponse({"error": {"code": code, "message": message}}, status, headers=headers)


def invalid(message="Check the role and upload fields, then try again."):
    return ApiError(422, "invalid_input", message)


class RequestLimits:
    """Bound incoming bytes before multipart processing and add security headers."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = dict(scope.get("headers", []))
        response_started = False

        async def secured_send(message):
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
                result = list(message.get("headers", []))
                result.extend([
                    (b"cache-control", b"no-store"),
                    (b"x-content-type-options", b"nosniff"),
                    (b"x-frame-options", b"DENY"),
                    (b"referrer-policy", b"no-referrer"),
                    (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
                    (b"content-security-policy", b"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; font-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"),
                ])
                message["headers"] = result
            await send(message)

        if scope.get("method") == "POST" and scope.get("path", "").startswith("/api/"):
            origin = headers.get(b"origin")
            if (headers.get(b"sec-fetch-site") == b"cross-site" or
                    (origin is not None and not self.same_origin(origin, headers.get(b"host", b"")))):
                await error_response(403, "origin", "Open the application from its own address.")(
                    scope, receive, secured_send)
                return
            limit = MAX_REQUEST if scope["path"] == "/api/screen" else MAX_JSON
            declared = headers.get(b"content-length", b"")
            if declared and (not declared.isdigit() or int(declared) > limit):
                await error_response(413, "too_large", "The request exceeds the upload limit.")(
                    scope, receive, secured_send)
                return
            data = bytearray()
            deadline = time.monotonic() + 20
            while True:
                try:
                    packet = await asyncio.wait_for(receive(), timeout=max(0, deadline - time.monotonic()))
                except TimeoutError:
                    await error_response(408, "upload_timeout", "The upload took too long.")(
                        scope, receive, secured_send)
                    return
                if packet["type"] != "http.request":
                    return
                chunk = packet.get("body", b"")
                if len(data) + len(chunk) > limit:
                    await error_response(413, "too_large", "The request exceeds the upload limit.")(
                        scope, receive, secured_send)
                    return
                data.extend(chunk)
                if not packet.get("more_body", False):
                    break
            body = bytes(data)
            del data
            delivered = False
            original_receive = receive

            async def replay():
                nonlocal delivered
                if not delivered:
                    delivered = True
                    return {"type": "http.request", "body": body, "more_body": False}
                return await original_receive()
            receive = replay
        try:
            await self.app(scope, receive, secured_send)
        except Exception as exc:
            LOG.error("Request failed. type=%s", type(exc).__name__)
            if not response_started:
                await error_response(500, "internal_error", "The request could not be completed. Please retry.")(
                    scope, receive, secured_send)

    @staticmethod
    def same_origin(origin, host):
        try:
            parsed = urlsplit(origin.decode("ascii"))
            return parsed.scheme in ("http", "https") and parsed.netloc.lower() == host.decode("ascii").lower()
        except (UnicodeError, ValueError):
            return False


class ProviderBudget:
    """Single-worker in-memory rolling budget. Reserve first attempts atomically."""

    def __init__(self):
        self.calls = deque()
        self.clients = defaultdict(deque)
        self.reserved = 0

    def prune(self):
        now = time.monotonic()
        while self.calls and self.calls[0] <= now - 3600:
            self.calls.popleft()
        for key, queue in list(self.clients.items()):
            while queue and queue[0] <= now - 60:
                queue.popleft()
            if not queue:
                del self.clients[key]
        return now

    @asynccontextmanager
    async def reservation(self, client, count):
        now = self.prune()
        if count and (len(self.clients.get(client, ())) >= 6 or
                      len(self.calls) + self.reserved + count > 120):
            raise ApiError(429, "budget", "The demo has reached its request allowance. Try again later.")
        if count:
            self.clients[client].append(now)
        self.reserved += count
        remaining = count

        async def claim():
            nonlocal remaining
            stamp = self.prune()
            if remaining:
                remaining -= 1
                self.reserved -= 1
            elif len(self.calls) + self.reserved >= 120:
                return False
            self.calls.append(stamp)
            return True

        try:
            yield claim
        finally:
            self.reserved -= remaining


budget = ProviderBudget()
app = FastAPI(title="Rolewise", version="1.0.0", docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(RequestLimits)
app.mount("/static", StaticFiles(directory=STATIC, check_dir=False), name="static")
app.mount("/sample", StaticFiles(directory=SAMPLES), name="sample")


def settings():
    mode = os.getenv("APP_MODE", "fixture").strip().lower()
    provider = os.getenv("AI_PROVIDER", "gemini").strip().lower()
    if mode not in {"fixture", "live"} or provider not in {"gemini", "openai"}:
        raise ApiError(503, "configuration", "The server configuration needs attention.")
    if mode == "live":
        key_name = "GEMINI_API_KEY" if provider == "gemini" else "OPENAI_API_KEY"
        if not os.getenv(key_name, "").strip():
            raise ApiError(503, "configuration", "The AI provider key is missing on the server.")
    return mode, provider


@asynccontextmanager
async def adapter_for(request, count):
    mode, provider = settings()
    client = request.client.host if request.client else "unknown"
    sample_role = json.loads((SAMPLES / "approved.json").read_text(encoding="utf-8"))
    sample_jd = (SAMPLES / "jd.txt").read_text(encoding="utf-8").strip()

    async def create(claim):
        return Adapter(
            mode=mode, provider=provider,
            model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite") if provider == "gemini"
            else os.getenv("OPENAI_MODEL", "gpt-5.4-mini"),
            embedding_model=os.getenv("GEMINI_EMBEDDING_MODEL", "gemini-embedding-001") if provider == "gemini"
            else os.getenv("EMBEDDING_MODEL", "text-embedding-3-small"),
            api_key=os.getenv("GEMINI_API_KEY" if provider == "gemini" else "OPENAI_API_KEY"),
            sample_role=sample_role, sample_jd=sample_jd, claim_call=claim,
        )

    async with budget.reservation(client, count if mode == "live" else 0) as claim:
        adapter = await create(claim if mode == "live" else None)
        try:
            yield adapter
        finally:
            await adapter.aclose()


@app.exception_handler(ApiError)
async def api_error(_, exc):
    return error_response(exc.status, exc.code, exc.message)


@app.exception_handler(RequestValidationError)
async def validation_error(_, exc):
    return error_response(422, "invalid_input", "Review the required fields and criteria.")


@app.exception_handler(HTTPException)
async def http_error(_, exc):
    status = exc.status_code
    return error_response(status, "request_error", "The requested operation could not be completed.")


@app.exception_handler(Exception)
async def unexpected_error(request, exc):
    LOG.error("Request failed. type=%s", type(exc).__name__)
    return error_response(500, "internal_error", "The request could not be completed. Please retry.")


@app.get("/")
async def index():
    return FileResponse(STATIC / "index.html", media_type="text/html")


@app.get("/api/health")
async def health():
    mode, _ = settings()
    return {"status": "ok", "mode": mode, "contract": 1}


async def read_json(request, schema):
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
        raise invalid("Send the request as JSON.")
    try:
        return schema.model_validate_json(await request.body())
    except (ValidationError, ValueError):
        raise invalid() from None


@app.post("/api/role")
async def extract_role(request: Request):
    data = await read_json(request, DraftRequest)
    try:
        async with adapter_for(request, 1) as adapter:
            role = await asyncio.wait_for(adapter.draft(data.jd), timeout=30)
    except UnsupportedDraft as exc:
        raise ApiError(502, "draft_unavailable", str(exc)) from None
    except InvalidEvidence:
        raise ApiError(502, "invalid_draft", "The AI draft was incomplete. Edit the role manually.") from None
    except ProviderError as exc:
        if exc.status == 429:
            raise ApiError(429, "provider_budget", "The AI provider is temporarily rate limited. Try again later.") from None
        raise ApiError(503, "provider_error", "The AI provider is unavailable. Retry or enter the rubric manually.") from None
    except TimeoutError:
        raise ApiError(503, "provider_error", "The AI provider is unavailable. Retry or enter the rubric manually.") from None
    return {"role": role.model_dump(mode="json")}


@app.post("/api/screen")
async def screen(request: Request):
    if not request.headers.get("content-type", "").lower().startswith("multipart/form-data;"):
        raise invalid("Send one approved role and a batch of resumes.")
    try:
        async with request.form(max_files=10, max_fields=1, max_part_size=MAX_JSON) as form:
            roles = form.getlist("role")
            files = form.getlist("files")
            if (set(form.keys()) != {"role", "files"} or len(roles) != 1 or
                    not isinstance(roles[0], str) or not 1 <= len(files) <= 10 or
                    not all(isinstance(file, UploadFile) for file in files)):
                raise invalid("Provide a single approved role and one to ten files.")
            try:
                role = ApprovedRole.model_validate_json(roles[0])
            except ValidationError:
                raise invalid("Review the role and confirm one or more required criteria.") from None
            sizes = sum(file.size or 0 for file in files)
            if sizes > 10 * MIB:
                raise ApiError(413, "too_large", "The combined resume upload must be under 10 MiB.")
            uploads = []
            for file in files:
                uploads.append((file.filename or "", await file.read(2 * MIB + 1)))
    except (HTTPException, ClientDisconnect):
        raise invalid("Invalid upload. Select up to ten supported files.") from None
    documents = await asyncio.to_thread(prepare, uploads, sample_dir=SAMPLES / "resumes")
    count = sum(isinstance(item, Document) for item in documents)
    if count:
        async with adapter_for(request, count) as adapter:
            result = await review(role, documents, adapter)
    else:
        result = await review(role, documents, None)
    return ScreenResponse.model_validate(result).model_dump(mode="json")


@app.post("/api/posting")
async def posting(request: Request):
    data = await read_json(request, PostingRequest)
    return compose(data.role)
