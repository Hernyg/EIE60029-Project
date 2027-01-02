import asyncio
import hashlib
import hmac
import re
import secrets
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated, Literal

import httpx
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Depends, FastAPI, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.openapi.utils import get_openapi
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import bindparam, create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from app.catalogue import register_catalogue_routes
from app.errors import Error
from app.notification_delivery import NotificationDispatcher, smtp_configuration
from app.roles import register_role_routes
from app.schemas import (
    ERROR_RESPONSES,
    ErrorResult,
    Identity,
    LoginResult,
    RepairTechnicianList,
    RoomApprovalAuthority,
    RoomApprovalPolicy,
    RoomList,
)
from app.settings import Settings
from app.shared_events import register_shared_event_routes
from app.working_calendar import WorkingCalendar, read_calendar

ASSETS = Path(__file__).parent / "static"
CLASSROOM_SOURCES = {
    "classroom-applications.js": ("app", "text/javascript"),
    "room-picker.js": ("app", "text/javascript"),
    "approver-dashboard.js": ("app", "text/javascript"),
    "classroom-applications.css": ("preview", "text/css"),
    "approver-dashboard.css": ("preview", "text/css"),
}
SESSION_COOKIE = "campus_session"
CSRF_COOKIE = "campus_csrf"
APPROVAL_ERRORS = {**ERROR_RESPONSES, 404: {"model": ErrorResult}}


class Login(BaseModel):
    model_config = ConfigDict(extra="forbid")
    identifier: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=1, max_length=128)
    transport: Literal["cookie", "bearer"] = "cookie"


class PasswordChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=15, max_length=128)


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def create_app(settings=None, clock=None):
    settings = settings or Settings()
    clock = clock or (lambda: datetime.now(UTC))
    if len(settings.csrf_secret) < 32:
        raise ValueError("Configure D_CSRF_SECRET with at least 32 random characters")
    approval_calendar = read_calendar(settings.working_calendar_file)
    if settings.working_calendar_required and approval_calendar is None:
        raise ValueError("Configure a valid approval working calendar")
    engine = create_engine(
        settings.database_url, pool_pre_ping=True, connect_args={"connect_timeout": 3}
    )
    smtp = smtp_configuration(settings.smtp_config_file)
    hasher = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)
    dummy_hash = hasher.hash(secrets.token_urlsafe(32))

    @asynccontextmanager
    async def lifespan(app):
        stop_delivery = asyncio.Event()
        delivery = None
        if smtp is not None:
            dispatcher = NotificationDispatcher(engine, smtp, clock)
            delivery = asyncio.create_task(dispatcher.run(stop_delivery))
        try:
            yield
        finally:
            stop_delivery.set()
            if delivery is not None:
                await delivery
            engine.dispose()

    app = FastAPI(
        title="Campus D shared service",
        version="0.1.0",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
    )
    app.state.engine = engine

    @app.exception_handler(Error)
    async def application_error(request, exc):
        return JSONResponse(
            status_code=exc.status,
            headers=exc.headers,
            content={"error": {"code": exc.code, "message": exc.message}},
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error(request, exc):
        # Do not echo request input: validation errors may contain a supplied password.
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "VALIDATION_ERROR",
                    "message": "Invalid request fields or pagination.",
                }
            },
        )

    @app.exception_handler(SQLAlchemyError)
    async def database_error(request, exc):
        return JSONResponse(
            status_code=503,
            content={
                "error": {
                    "code": "SERVICE_UNAVAILABLE",
                    "message": "Service temporarily unavailable.",
                }
            },
        )

    @app.middleware("http")
    async def security_headers(request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        )
        return response

    def database():
        with engine.connect() as connection:
            yield connection

    def signature(nonce):
        return hmac.new(settings.csrf_secret.encode(), nonce.encode(), hashlib.sha256).hexdigest()

    def csrf_guard(request):
        origin = request.headers.get("origin")
        if origin is not None and origin != settings.origin:
            raise Error(403, "CSRF_REJECTED", "Untrusted request origin.")
        # JSON bearer clients without ambient cookies are not subject to browser CSRF.
        if origin is None and not request.cookies:
            return
        cookie = request.cookies.get(CSRF_COOKIE, "")
        header = request.headers.get("x-csrf-token", "")
        nonce, _, signed = cookie.partition(".")
        if (
            not nonce
            or not hmac.compare_digest(cookie, header)
            or not hmac.compare_digest(signature(nonce), signed)
        ):
            raise Error(403, "CSRF_REJECTED", "Missing or invalid CSRF token.")

    def audit(connection, user_id, action, outcome):
        connection.execute(
            text("""INSERT INTO d.audit_events
            (occurred_at, user_id, action, outcome) VALUES (:now, :user, :action, :outcome)"""),
            {"now": clock(), "user": user_id, "action": action, "outcome": outcome},
        )

    def authenticate(request: Request, connection=Depends(database)):
        cookie = request.cookies.get(SESSION_COOKIE)
        authorization = request.headers.get("authorization")
        bearer = None
        if authorization:
            scheme, _, bearer = authorization.partition(" ")
            if scheme.lower() != "bearer" or not bearer or " " in bearer:
                raise Error(401, "UNAUTHENTICATED", "A valid session is required.")
        if cookie and bearer and not hmac.compare_digest(cookie, bearer):
            raise Error(400, "CONFLICTING_CREDENTIALS", "Use one session credential.")
        token = bearer or cookie
        if not token or len(token) > 256:
            raise Error(401, "UNAUTHENTICATED", "A valid session is required.")
        row = (
            connection.execute(
                text("""SELECT u.*, s.token_hash FROM d.sessions s
            JOIN d.users u ON u.id=s.user_id WHERE s.token_hash=:hash
            AND s.revoked_at IS NULL AND s.expires_at > :now"""),
                {"hash": digest(token), "now": clock()},
            )
            .mappings()
            .one_or_none()
        )
        if row is None:
            raise Error(401, "UNAUTHENTICATED", "A valid session is required.")
        if not row["active"]:
            connection.execute(
                text("UPDATE d.sessions SET revoked_at=:now WHERE user_id=:user"),
                {"now": clock(), "user": row["id"]},
            )
            connection.commit()
            raise Error(401, "UNAUTHENTICATED", "A valid session is required.")
        user = dict(row)
        user["roles"] = list(
            connection.execute(
                text("""SELECT role_id FROM d.user_roles
          WHERE user_id=:user ORDER BY role_id"""),
                {"user": user["id"]},
            ).scalars()
        )
        user["permissions"] = list(
            connection.execute(
                text("""SELECT DISTINCT rp.permission_id
          FROM d.role_permissions rp JOIN d.user_roles ur ON ur.role_id=rp.role_id
          WHERE ur.user_id=:user ORDER BY rp.permission_id"""),
                {"user": user["id"]},
            ).scalars()
        )
        return user

    @app.get("/api/v1/auth/csrf")
    def csrf(response: Response):
        nonce = secrets.token_urlsafe(32)
        token = nonce + "." + signature(nonce)
        response.set_cookie(
            CSRF_COOKIE,
            token,
            secure=settings.secure_cookies,
            httponly=False,
            samesite="strict",
            max_age=3600,
        )
        return {"csrf_token": token}

    def throttle(connection, now, buckets):
        for key, limit in buckets:
            attempts = connection.execute(
                text("""INSERT INTO d.login_buckets
              (key, started_at, attempts) VALUES (:key, :now, 1)
              ON CONFLICT (key) DO UPDATE SET
                started_at=CASE WHEN d.login_buckets.started_at <= :cutoff
                  THEN :now ELSE d.login_buckets.started_at END,
                attempts=CASE WHEN d.login_buckets.started_at <= :cutoff
                  THEN 1 ELSE d.login_buckets.attempts + 1 END
              RETURNING attempts"""),
                {
                    "key": digest(key),
                    "now": now,
                    "cutoff": now - timedelta(seconds=settings.login_window_seconds),
                },
            ).scalar_one()
            connection.commit()
            if attempts > limit:
                raise Error(
                    429,
                    "LOGIN_THROTTLED",
                    "Too many login attempts; try again shortly.",
                    {"Retry-After": str(settings.login_window_seconds)},
                )

    @app.post(
        "/api/v1/auth/login",
        response_model=LoginResult,
        response_model_exclude_none=True,
        responses=ERROR_RESPONSES,
    )
    def login(payload: Login, request: Request, response: Response, connection=Depends(database)):
        csrf_guard(request)
        now = clock()
        ip = request.client.host if request.client else "unknown"
        throttle(
            connection,
            now,
            [
                ("ip:" + ip, settings.ip_login_limit),
                (ip + ":" + payload.identifier, settings.login_limit),
            ],
        )
        user = (
            connection.execute(
                text("SELECT * FROM d.users WHERE identifier=:identifier FOR NO KEY UPDATE"),
                {"identifier": payload.identifier},
            )
            .mappings()
            .one_or_none()
        )
        try:
            valid = hasher.verify(user["password_hash"] if user else dummy_hash, payload.password)
        except (VerificationError, InvalidHashError):
            valid = False
        if not valid or not user or not user["active"]:
            audit(connection, user["id"] if user else None, "login", "denied")
            connection.commit()
            raise Error(401, "INVALID_CREDENTIALS", "Invalid identifier or password.")
        token = secrets.token_urlsafe(32)
        connection.execute(
            text("""INSERT INTO d.sessions
          (token_hash, user_id, created_at, expires_at) VALUES (:hash, :user, :now, :expiry)"""),
            {
                "hash": digest(token),
                "user": user["id"],
                "now": now,
                "expiry": now + timedelta(seconds=settings.session_seconds),
            },
        )
        audit(connection, user["id"], "login", "allowed")
        connection.commit()
        result = {
            "user_id": user["id"],
            "expires_in": settings.session_seconds,
            "password_change_required": user["password_change_required"],
        }
        if payload.transport == "cookie":
            response.set_cookie(
                SESSION_COOKIE,
                token,
                httponly=True,
                secure=settings.secure_cookies,
                samesite="strict",
                max_age=settings.session_seconds,
            )
        else:
            result.update({"access_token": token, "token_type": "Bearer"})
        return result

    @app.get("/api/v1/auth/me", response_model=Identity, responses=ERROR_RESPONSES)
    def me(user=Depends(authenticate)):
        return {
            key: user[key]
            for key in [
                "id",
                "identifier",
                "department_id",
                "roles",
                "permissions",
                "password_change_required",
            ]
        }

    @app.post("/api/v1/auth/logout", status_code=204, responses=ERROR_RESPONSES)
    def logout(request: Request, user=Depends(authenticate), connection=Depends(database)):
        csrf_guard(request)
        connection.execute(
            text("UPDATE d.sessions SET revoked_at=:now WHERE token_hash=:hash"),
            {"now": clock(), "hash": user["token_hash"]},
        )
        audit(connection, user["id"], "logout", "allowed")
        connection.commit()
        return signed_out()

    def signed_out():
        response = Response(status_code=204)
        response.delete_cookie(SESSION_COOKIE)
        response.delete_cookie(CSRF_COOKIE)
        return response

    @app.post("/api/v1/auth/password", status_code=204, responses=ERROR_RESPONSES)
    def change_password(
        payload: PasswordChange,
        request: Request,
        user=Depends(authenticate),
        connection=Depends(database),
    ):
        csrf_guard(request)
        throttle(connection, clock(), [("password-change:" + user["id"], settings.login_limit)])
        # Login takes the same lock before verifying a password and issuing a session.
        account = (
            connection.execute(
                text("SELECT * FROM d.users WHERE id=:id FOR NO KEY UPDATE"),
                {"id": user["id"]},
            )
            .mappings()
            .one_or_none()
        )
        if account is None or not account["active"]:
            raise Error(401, "UNAUTHENTICATED", "A valid session is required.")
        now = clock()
        session = connection.execute(
            text("""SELECT token_hash FROM d.sessions WHERE token_hash=:hash
            AND revoked_at IS NULL AND expires_at > :now FOR UPDATE"""),
            {"hash": user["token_hash"], "now": now},
        ).scalar_one_or_none()
        if session is None:
            raise Error(401, "UNAUTHENTICATED", "A valid session is required.")
        if not account["password_change_required"]:
            raise Error(
                403, "PASSWORD_CHANGE_NOT_REQUIRED", "This account has no temporary password."
            )
        try:
            valid = hasher.verify(account["password_hash"], payload.current_password)
        except (VerificationError, InvalidHashError):
            valid = False
        if not valid:
            audit(connection, user["id"], "password.change", "denied")
            connection.commit()
            raise Error(403, "INVALID_CURRENT_PASSWORD", "The current password is incorrect.")
        if payload.new_password == payload.current_password or not payload.new_password.strip():
            raise Error(422, "INVALID_NEW_PASSWORD", "Choose a different, non-blank password.")
        connection.execute(
            text("""UPDATE d.users SET password_hash=:hash, password_change_required=false
            WHERE id=:user"""),
            {"hash": hasher.hash(payload.new_password), "user": user["id"]},
        )
        connection.execute(
            text("""UPDATE d.sessions SET revoked_at=:now WHERE user_id=:user
            AND revoked_at IS NULL"""),
            {"now": now, "user": user["id"]},
        )
        audit(connection, user["id"], "password.change", "allowed")
        connection.commit()
        return signed_out()

    @app.get("/api/v1/rooms", response_model=RoomList, responses=ERROR_RESPONSES)
    def rooms(
        limit: Annotated[int, Query(ge=1, le=100)] = 20,
        offset: Annotated[int, Query(ge=0, le=100000)] = 0,
        user=Depends(authenticate),
        connection=Depends(database),
    ):
        if user["password_change_required"]:
            raise Error(403, "PASSWORD_CHANGE_REQUIRED", "Change your password before continuing.")
        if "catalogue.room.read" not in user["permissions"]:
            audit(connection, user["id"], "catalogue.room.read", "denied")
            connection.commit()
            raise Error(403, "PERMISSION_DENIED", "You cannot view the room catalogue.")
        total = connection.execute(text("SELECT count(*) FROM d.rooms WHERE active")).scalar_one()
        rows = (
            connection.execute(
                text("""SELECT id, building, number, name, ownership,
            department_id, opening_hours, booking_modes, active FROM d.rooms
            WHERE active ORDER BY id LIMIT :limit OFFSET :offset"""),
                {"limit": limit, "offset": offset},
            )
            .mappings()
            .all()
        )
        return {
            "items": [{**row, "time_zone": "Asia/Shanghai"} for row in rows],
            "total": total,
            "limit": limit,
            "offset": offset,
        }

    # A caller's credential identifies its service and allowed operations.
    event_scopes = {"audit.events.write", "notifications.write"}
    catalogue_scopes = {"catalogue.room.read", "catalogue.seat.read"}
    service_scopes = {
        "m1": (settings.m1_service_token, event_scopes | catalogue_scopes),
        "m2": (
            settings.m2_service_token,
            event_scopes | {"classroom.approval_policy.read", "classroom.approval_authority.check"},
        ),
        "m3": (settings.m3_service_token, event_scopes | catalogue_scopes),
    }

    def service_scope(scope):
        def verify(request: Request):
            supplied = request.headers.get("x-service-token", "")
            for name, (secret, scopes) in service_scopes.items():
                if (
                    secret
                    and 0 < len(supplied) <= 256
                    and hmac.compare_digest(supplied.encode(), secret.encode())
                ):
                    if scope not in scopes:
                        raise Error(403, "PERMISSION_DENIED", "Service not permitted here.")
                    return name
            raise Error(401, "SERVICE_UNAUTHENTICATED", "A valid service credential is required.")

        return Depends(verify)

    register_shared_event_routes(
        app, database, authenticate, service_scope, clock, settings.notification_capture
    )
    register_catalogue_routes(app, database, authenticate, service_scope, csrf_guard, audit)
    register_role_routes(app, database, authenticate, csrf_guard, audit)

    @app.get(
        "/api/v1/approval-calendar",
        response_model=WorkingCalendar,
        responses=ERROR_RESPONSES,
    )
    def working_calendar(service=service_scope("classroom.approval_policy.read")):
        if approval_calendar is None:
            raise Error(503, "WORKING_CALENDAR_UNAVAILABLE", "Working calendar is unavailable.")
        return approval_calendar

    def active_classroom(connection, room_id):
        row = connection.execute(
            text("""SELECT id, campus_id, approval_stage_count, approval_policy_revision
                    FROM d.rooms r
                    WHERE r.id=:room_id AND r.active AND r.booking_modes ? 'whole_room'"""),
            {"room_id": room_id},
        ).one_or_none()
        if row is None:
            raise Error(404, "ROOM_APPROVAL_POLICY_NOT_FOUND", "Room approval policy unavailable.")
        return row

    @app.get(
        "/api/v1/rooms/{room_id}/approval-policy",
        response_model=RoomApprovalPolicy,
        responses=APPROVAL_ERRORS,
    )
    def approval_policy(
        room_id: str,
        service=service_scope("classroom.approval_policy.read"),
        connection=Depends(database),
    ):
        """Service-only: M2 reads the current policy without a user session."""
        room = active_classroom(connection, room_id)
        return {
            "room_id": room.id,
            "policy_revision": room.approval_policy_revision,
            "required_stages": list(range(1, room.approval_stage_count + 1)),
        }

    @app.get(
        "/api/v1/rooms/{room_id}/approval-authority",
        response_model=RoomApprovalAuthority,
        responses=APPROVAL_ERRORS,
    )
    def approval_authority(
        room_id: str,
        stage: Annotated[int, Query(ge=1, le=2)],
        service=service_scope("classroom.approval_authority.check"),
        user=Depends(authenticate),
        connection=Depends(database),
    ):
        """Checks the approver's live permission and room (stage 1) or campus (stage 2).

        The room's current stage count is deliberately not consulted: M2 keeps the stages it
        captured at submission, so a later policy change cannot strand a pending stage 2.
        """
        if user["password_change_required"]:
            raise Error(403, "PASSWORD_CHANGE_REQUIRED", "Change your password before continuing.")
        if "classroom.approval.decide" not in user["permissions"]:
            raise Error(403, "PERMISSION_DENIED", "You cannot act on this approval stage.")
        room = active_classroom(connection, room_id)
        if stage == 1:
            assigned = connection.execute(
                text("SELECT 1 FROM d.room_approvers WHERE room_id=:room AND user_id=:user"),
                {"room": room.id, "user": user["id"]},
            ).first()
        else:
            assigned = (
                room.campus_id is not None
                and connection.execute(
                    text(
                        "SELECT 1 FROM d.campus_approvers WHERE campus_id=:campus AND user_id=:user"
                    ),
                    {"campus": room.campus_id, "user": user["id"]},
                ).first()
            )
        if not assigned:
            raise Error(403, "PERMISSION_DENIED", "You cannot act on this approval stage.")
        return {"room_id": room.id, "stage": stage, "allowed": True}

    @app.get(
        "/api/v1/repair-technicians", response_model=RepairTechnicianList, responses=ERROR_RESPONSES
    )
    def repair_technicians(
        reference: Annotated[str | None, Query(min_length=1, max_length=128)] = None,
        limit: Annotated[int, Query(ge=1, le=100)] = 100,
        offset: Annotated[int, Query(ge=0, le=100000)] = 0,
        user=Depends(authenticate),
        connection=Depends(database),
    ):
        if user["password_change_required"] or not set(user["roles"]) & {
            "dispatcher",
            "administrator",
        }:
            audit(connection, user["id"], "repair_technicians", "denied")
            connection.commit()
            raise Error(403, "PERMISSION_DENIED", "Only dispatchers may look up technicians.")
        where = """u.active AND EXISTS (SELECT 1 FROM d.user_roles r
                    WHERE r.user_id=u.id AND r.role_id='technician')"""
        params = {"reference": reference, "limit": limit, "offset": offset}
        if reference is not None:
            where += " AND (u.id=:reference OR u.identifier=:reference)"
        total = connection.execute(
            text(f"SELECT count(*) FROM d.users u WHERE {where}"), params
        ).scalar_one()
        rows = (
            connection.execute(
                text(f"""SELECT u.id, u.identifier FROM d.users u
            WHERE {where} ORDER BY u.identifier, u.id LIMIT :limit OFFSET :offset"""),
                params,
            )
            .mappings()
            .all()
        )
        return {
            "items": [dict(row) for row in rows],
            "total": total,
            "limit": limit,
            "offset": offset,
        }

    @app.get("/health/live")
    def live():
        return {"status": "ok"}

    @app.get("/health/ready")
    def ready(connection=Depends(database)):
        connection.execute(text("SELECT 1 FROM d.rooms LIMIT 1"))
        return {"status": "ok"}

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(ASSETS / "index.html")

    @app.get("/admin", include_in_schema=False)
    def administration(request: Request, connection=Depends(database)):
        if not request.cookies.get(SESSION_COOKIE):
            return RedirectResponse("/", status_code=303)
        try:
            user = authenticate(request, connection)
        except Error as exc:
            if exc.status != 401:
                raise
            return RedirectResponse("/", status_code=303)
        if user["password_change_required"]:
            return RedirectResponse("/", status_code=303)
        if not {"catalogue.manage", "rbac.roles.manage"}.intersection(user["permissions"]):
            raise Error(403, "PERMISSION_DENIED", "Administration requires management permission.")
        return FileResponse(ASSETS.parent / "admin.html")

    def repair_session(request: Request, connection=Depends(database)):
        token = request.cookies.get(SESSION_COOKIE)
        if not token or "authorization" in request.headers:
            raise Error(401, "UNAUTHENTICATED", "Sign in through the shared browser login.")
        user = authenticate(request, connection)
        if user["password_change_required"]:
            raise Error(403, "PASSWORD_CHANGE_REQUIRED", "Change your password before continuing.")
        return token

    def module_page(request, connection, page):
        try:
            repair_session(request, connection)
        except Error as exc:
            if exc.status != 401:
                raise
            return RedirectResponse("/", status_code=303)
        return FileResponse(ASSETS.parent / page)

    async def relay(
        request,
        token,
        base_url,
        prefix,
        unavailable,
        extra_headers=None,
        module_errors=False,
        on_success=None,
    ):
        """Forward a same-origin browser call to a module as a bearer request.

        With module_errors, a 503 carrying the module's own error envelope is passed through
        so the page can show the module's retry guidance; other 5xx become `unavailable`.
        """
        payload = None
        if request.method in ("POST", "PUT"):
            csrf_guard(request)
            try:
                payload = await request.json()
            except ValueError:
                raise Error(422, "VALIDATION_ERROR", "Expected a JSON object.") from None
            if not isinstance(payload, dict):
                raise Error(422, "VALIDATION_ERROR", "Expected a JSON object.")

        route = request.scope["route"].path.removeprefix(prefix)
        path = route.format(**request.path_params)
        headers = {"Authorization": f"Bearer {token}", **(extra_headers or {})}
        try:
            async with httpx.AsyncClient(timeout=3, trust_env=False) as upstream:
                result = await upstream.request(
                    request.method,
                    f"{base_url.rstrip('/')}/api/v1{path}",
                    params=request.query_params.multi_items(),
                    headers=headers,
                    json=payload,
                )
            if result.is_success or result.is_client_error:
                body = result.json()
                if result.is_success and on_success is not None:
                    body = on_success(body)
                return JSONResponse(body, status_code=result.status_code)
            if module_errors and result.status_code == 503:
                body = result.json()
                error = body.get("error") if isinstance(body, dict) else None
                if (
                    isinstance(error, dict)
                    and set(error) == {"code", "message"}
                    and all(isinstance(value, str) for value in error.values())
                ):
                    return JSONResponse({"error": error}, status_code=503)
        except (httpx.HTTPError, ValueError):
            pass
        raise unavailable

    @app.get("/repairs", include_in_schema=False)
    def repairs_page(request: Request, connection=Depends(database)):
        return module_page(request, connection, "repairs.html")

    @app.get("/api/v1/repairs/tickets", include_in_schema=False)
    @app.post("/api/v1/repairs/tickets", include_in_schema=False)
    @app.get("/api/v1/repairs/tickets/{ticket_id}", include_in_schema=False)
    @app.post("/api/v1/repairs/tickets/{ticket_id}/dispatch", include_in_schema=False)
    @app.get("/api/v1/repairs/tickets/{ticket_id}/events", include_in_schema=False)
    @app.post("/api/v1/repairs/tickets/{ticket_id}/start", include_in_schema=False)
    @app.post("/api/v1/repairs/tickets/{ticket_id}/complete", include_in_schema=False)
    @app.post("/api/v1/repairs/tickets/{ticket_id}/accept", include_in_schema=False)
    @app.post("/api/v1/repairs/tickets/{ticket_id}/reject", include_in_schema=False)
    @app.post("/api/v1/repairs/tickets/{ticket_id}/cancel", include_in_schema=False)
    @app.post("/api/v1/repairs/tickets/{ticket_id}/rating", include_in_schema=False)
    @app.post("/api/v1/repairs/tickets/{ticket_id}/followup", include_in_schema=False)
    async def repair_tickets(
        request: Request, token=Depends(repair_session), connection=Depends(database)
    ):
        ticket_id = request.path_params.get("ticket_id")
        if ticket_id is not None and not re.fullmatch(r"[a-zA-Z0-9-]{1,80}", ticket_id):
            raise Error(404, "TICKET_NOT_FOUND", "Ticket not found.")
        unavailable = Error(503, "REPAIRS_UNAVAILABLE", "Repair service temporarily unavailable.")

        def add_room_labels(body):
            if ticket_id is None:
                tickets = body.get("items") if isinstance(body, dict) else None
            else:
                tickets = [body]
            if not isinstance(tickets, list) or any(
                not isinstance(ticket, dict) or not isinstance(ticket.get("room_id"), str)
                for ticket in tickets
            ):
                raise Error(503, "ROOM_METADATA_UNAVAILABLE", "Room locations unavailable.")
            room_ids = {ticket["room_id"] for ticket in tickets}
            if not room_ids:
                return body
            rows = connection.execute(
                text("SELECT id, name, building FROM d.rooms WHERE id IN :ids").bindparams(
                    bindparam("ids", expanding=True)
                ),
                {"ids": sorted(room_ids)},
            ).mappings()
            labels = {row["id"]: {"name": row["name"], "building": row["building"]} for row in rows}
            if len(labels) != len(room_ids):
                raise Error(503, "ROOM_METADATA_UNAVAILABLE", "Room locations unavailable.")
            for ticket in tickets:
                ticket["room"] = labels[ticket["room_id"]]
            return body

        route = request.scope["route"].path
        enrich = request.method == "GET" and route in {
            "/api/v1/repairs/tickets",
            "/api/v1/repairs/tickets/{ticket_id}",
        }
        return await relay(
            request,
            token,
            settings.m3_base_url,
            "/api/v1/repairs",
            unavailable,
            on_success=add_room_labels if enrich else None,
        )

    @app.get("/bookings", include_in_schema=False)
    def bookings_page(request: Request, connection=Depends(database)):
        return module_page(request, connection, "bookings.html")

    @app.get("/api/v1/reservations/availability", include_in_schema=False)
    @app.get(
        "/api/v1/reservations/operations/rooms/{room_id}/reservations", include_in_schema=False
    )
    @app.get("/api/v1/reservations/bookings", include_in_schema=False)
    @app.post("/api/v1/reservations/bookings", include_in_schema=False)
    @app.get("/api/v1/reservations/bookings/{booking_id}", include_in_schema=False)
    @app.post("/api/v1/reservations/bookings/{booking_id}/rebook", include_in_schema=False)
    @app.post("/api/v1/reservations/bookings/{booking_id}/cancel", include_in_schema=False)
    @app.post("/api/v1/reservations/bookings/{booking_id}/check-in", include_in_schema=False)
    @app.post("/api/v1/reservations/bookings/{booking_id}/checkout", include_in_schema=False)
    @app.get("/api/v1/reservations/rooms/{room_id}/check-in-code", include_in_schema=False)
    @app.get("/api/v1/reservations/me/standing", include_in_schema=False)
    async def reservations(request: Request, token=Depends(repair_session)):
        booking_id = request.path_params.get("booking_id")
        if booking_id is not None and not re.fullmatch(r"[a-zA-Z0-9-]{1,80}", booking_id):
            raise Error(404, "BOOKING_NOT_FOUND", "Booking not found.")
        room_id = request.path_params.get("room_id")
        if room_id is not None and not re.fullmatch(r"[a-zA-Z0-9-]{1,64}", room_id):
            raise Error(404, "ROOM_NOT_FOUND", "Room not found.")
        extra = {}
        key = request.headers.get("idempotency-key")
        if key is not None:
            if not re.fullmatch(r"[a-zA-Z0-9-]{1,128}", key):
                raise Error(422, "VALIDATION_ERROR", "Invalid Idempotency-Key.")
            extra["Idempotency-Key"] = key
        unavailable = Error(
            503, "RESERVATIONS_UNAVAILABLE", "Booking service temporarily unavailable."
        )
        # module_errors: M1's own 503 (such as CHECK_IN_UNAVAILABLE) reaches the page.
        return await relay(
            request,
            token,
            settings.m1_base_url,
            "/api/v1/reservations",
            unavailable,
            extra,
            module_errors=True,
        )

    # EIE-69: M2 classroom applications. Explicit allowlist of the routes the teacher page and
    # approver dashboard use; M2's service-only repair-coordination routes are not relayed.
    @app.get("/classrooms", include_in_schema=False)
    def classrooms_page(request: Request, connection=Depends(database)):
        return module_page(request, connection, "classrooms.html")

    @app.get("/classrooms/approvals", include_in_schema=False)
    def classroom_approvals_page(request: Request, connection=Depends(database)):
        return module_page(request, connection, "classroom-approvals.html")

    @app.get("/classrooms/assets/{name}", include_in_schema=False)
    def classroom_assets(name: str):
        asset = CLASSROOM_SOURCES.get(name)
        if asset is None:
            raise Error(404, "ASSET_NOT_FOUND", "Classroom asset not found.")
        folder, media_type = asset
        packaged = ASSETS.parents[1] / "classroom-ui" / name
        source = ASSETS.parents[2] / "m2-classrooms" / folder / name
        path = packaged if packaged.is_file() else source
        if not path.is_file():
            raise Error(404, "ASSET_NOT_FOUND", "Classroom asset not found.")
        return FileResponse(path, media_type=media_type)

    @app.get("/api/v1/classrooms/applications", include_in_schema=False)
    @app.post("/api/v1/classrooms/applications", include_in_schema=False)
    @app.get("/api/v1/classrooms/applications/{application_id}", include_in_schema=False)
    @app.put("/api/v1/classrooms/applications/{application_id}", include_in_schema=False)
    @app.get("/api/v1/classrooms/applications/{application_id}/events", include_in_schema=False)
    @app.post("/api/v1/classrooms/applications/{application_id}/approve", include_in_schema=False)
    @app.post("/api/v1/classrooms/applications/{application_id}/reject", include_in_schema=False)
    @app.post("/api/v1/classrooms/applications/{application_id}/withdraw", include_in_schema=False)
    async def classroom_applications(request: Request, token=Depends(repair_session)):
        application_id = request.path_params.get("application_id")
        if application_id is not None and not re.fullmatch(r"[a-zA-Z0-9-]{1,80}", application_id):
            raise Error(404, "APPLICATION_NOT_FOUND", "Application not found.")
        unavailable = Error(
            503,
            "APPLICATIONS_UNAVAILABLE",
            "Classroom application service temporarily unavailable.",
        )
        return await relay(
            request,
            token,
            settings.m2_base_url,
            "/api/v1/classrooms",
            unavailable,
            module_errors=True,
        )

    app.mount("/static", StaticFiles(directory=ASSETS, check_dir=False), name="static")

    def openapi():
        if app.openapi_schema is None:
            schema = get_openapi(title=app.title, version=app.version, routes=app.routes)
            schema["components"]["securitySchemes"] = {
                "SessionCookie": {"type": "apiKey", "in": "cookie", "name": SESSION_COOKIE},
                "BearerSession": {"type": "http", "scheme": "bearer"},
                "ServiceToken": {"type": "apiKey", "in": "header", "name": "X-Service-Token"},
            }
            for path, method in [
                ("/api/v1/auth/me", "get"),
                ("/api/v1/rooms", "get"),
                ("/api/v1/auth/logout", "post"),
                ("/api/v1/audit-events", "get"),
                ("/api/v1/seats/{seat_id}", "get"),
                ("/api/v1/admin/rooms", "get"),
                ("/api/v1/admin/rooms", "post"),
                ("/api/v1/admin/rooms/{room_id}", "patch"),
                ("/api/v1/admin/rooms/{room_id}/opening-hours", "put"),
                ("/api/v1/admin/rooms/{room_id}/active", "put"),
                ("/api/v1/admin/rooms/{room_id}/seats", "get"),
                ("/api/v1/admin/rooms/{room_id}/seats", "post"),
                ("/api/v1/admin/seats/{seat_id}", "patch"),
                ("/api/v1/admin/seats/{seat_id}/active", "put"),
                ("/api/v1/admin/roles", "get"),
                ("/api/v1/admin/roles", "post"),
                ("/api/v1/admin/roles/{role_id}/permissions", "put"),
                ("/api/v1/admin/roles/{role_id}/members/{user_id}", "put"),
                ("/api/v1/admin/roles/{role_id}/members/{user_id}", "delete"),
            ]:
                schema["paths"][path][method]["security"] = [
                    {"SessionCookie": []},
                    {"BearerSession": []},
                ]
            rooms = "/api/v1/rooms/{room_id}"
            schema["paths"][rooms + "/approval-policy"]["get"]["security"] = [{"ServiceToken": []}]
            schema["paths"]["/api/v1/approval-calendar"]["get"]["security"] = [{"ServiceToken": []}]
            schema["paths"][rooms + "/approval-authority"]["get"]["security"] = [
                {"ServiceToken": [], "BearerSession": []}
            ]
            schema["paths"]["/api/v1/internal/audit-events"]["post"]["security"] = [
                {"ServiceToken": [], "BearerSession": []},
                {"ServiceToken": []},
            ]
            schema["paths"]["/api/v1/internal/notifications"]["post"]["security"] = [
                {"ServiceToken": []}
            ]
            for path in (
                "/api/v1/internal/seats/{seat_id}",
                "/api/v1/internal/rooms/{room_id}",
                "/api/v1/internal/rooms/{room_id}/seats",
            ):
                schema["paths"][path]["get"]["security"] = [{"ServiceToken": []}]
            app.openapi_schema = schema
        return app.openapi_schema

    app.openapi = openapi
    return app


application = create_app()
