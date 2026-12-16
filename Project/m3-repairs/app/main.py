import logging
import threading
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Annotated

import httpx
from fastapi import Depends, FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from app.classroom_client import ClassroomClient
from app.clients import AvailabilityClient, DirectoryClient
from app.schemas import (
    ERROR_RESPONSES,
    CancelRequest,
    CompleteRequest,
    DispatchRequest,
    FollowupRequest,
    RatingRequest,
    RejectRequest,
    ReportRequest,
    StartRequest,
    Ticket,
    TicketEvent,
    TicketList,
)
from app.settings import Settings
from app.workflow import Error, Repairs

STATUS_FILTER = Query(
    pattern="^(submitted|assigned|in_repair|pending_acceptance|closed|cancelled)$"
)
logger = logging.getLogger(__name__)


def create_app(settings=None, clock=None, http=None):
    """`http` lets tests route the real D/M1 clients through a controllable transport."""
    settings = settings or Settings()
    clock = clock or (lambda: datetime.now(UTC))
    owns_http = http is None
    http = http or httpx.Client(timeout=settings.http_timeout_seconds)
    engine = create_engine(
        settings.database_url, pool_pre_ping=True, connect_args={"connect_timeout": 3}
    )
    repairs = Repairs(
        engine,
        settings,
        clock,
        DirectoryClient(settings.d_base_url, http),
        AvailabilityClient(settings.m1_base_url, http, settings.m1_service_token),
        ClassroomClient(settings.m2_base_url, http, settings.m2_service_token)
        if settings.m2_base_url and settings.m2_service_token
        else None,
    )

    @asynccontextmanager
    async def lifespan(app):
        stop = threading.Event()
        worker = None
        if settings.sweep_seconds:

            def loop():
                while not stop.wait(settings.sweep_seconds):
                    try:
                        repairs.sweep()
                    except Exception as exc:
                        # Do not log connection strings, ticket contents or credentials.
                        logger.error(
                            "M3 maintenance sweep failed (%s); retrying.", type(exc).__name__
                        )

            worker = threading.Thread(target=loop, name="m3-maintenance", daemon=True)
            worker.start()
        try:
            yield
        finally:
            stop.set()
            if worker is not None:
                worker.join()
            if owns_http:
                http.close()
            engine.dispose()

    app = FastAPI(
        title="Campus M3 repairs service",
        version="0.1.0",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
    )
    app.state.repairs = repairs

    @app.exception_handler(Error)
    async def application_error(request, exc):
        error = {"code": exc.code, "message": exc.message}
        if exc.details is not None:
            error["details"] = exc.details
        return JSONResponse(status_code=exc.status, content={"error": error})

    @app.exception_handler(RequestValidationError)
    async def validation_error(request, exc):
        return JSONResponse(
            status_code=422,
            content={"error": {"code": "VALIDATION_ERROR", "message": "Invalid request fields."}},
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
        return response

    def actor(request: Request):
        # Bearer credentials only: no cookies are read, so browser CSRF does not apply.
        return repairs.authenticate(request.headers.get("authorization"))

    Actor = Annotated[tuple, Depends(actor)]

    @app.post("/api/v1/tickets", status_code=201, response_model=Ticket, responses=ERROR_RESPONSES)
    def report(payload: ReportRequest, who: Actor):
        return repairs.report(*who, payload)

    @app.get("/api/v1/tickets", response_model=TicketList, responses=ERROR_RESPONSES)
    def list_tickets(
        who: Actor,
        status: Annotated[str | None, STATUS_FILTER] = None,
        limit: Annotated[int, Query(ge=1, le=100)] = 20,
        offset: Annotated[int, Query(ge=0, le=100000)] = 0,
    ):
        items, total = repairs.list(*who, status, limit, offset)
        return {"items": items, "total": total, "limit": limit, "offset": offset}

    @app.get("/api/v1/tickets/{ticket_id}", response_model=Ticket, responses=ERROR_RESPONSES)
    def get_ticket(ticket_id: str, who: Actor):
        return repairs.get(*who, ticket_id)

    @app.get(
        "/api/v1/tickets/{ticket_id}/events",
        response_model=list[TicketEvent],
        responses=ERROR_RESPONSES,
    )
    def ticket_events(ticket_id: str, who: Actor):
        return repairs.events(*who, ticket_id)

    @app.post(
        "/api/v1/tickets/{ticket_id}/dispatch", response_model=Ticket, responses=ERROR_RESPONSES
    )
    def dispatch(ticket_id: str, payload: DispatchRequest, who: Actor):
        return repairs.dispatch(*who, ticket_id, payload.technician_id)

    @app.post("/api/v1/tickets/{ticket_id}/start", response_model=Ticket, responses=ERROR_RESPONSES)
    def start(ticket_id: str, payload: StartRequest, who: Actor):
        return repairs.start(*who, ticket_id, payload)

    @app.post(
        "/api/v1/tickets/{ticket_id}/complete", response_model=Ticket, responses=ERROR_RESPONSES
    )
    def complete(ticket_id: str, payload: CompleteRequest, who: Actor):
        return repairs.complete(*who, ticket_id, payload.note)

    @app.post(
        "/api/v1/tickets/{ticket_id}/accept", response_model=Ticket, responses=ERROR_RESPONSES
    )
    def accept(ticket_id: str, who: Actor):
        return repairs.accept(*who, ticket_id)

    @app.post(
        "/api/v1/tickets/{ticket_id}/reject", response_model=Ticket, responses=ERROR_RESPONSES
    )
    def reject(ticket_id: str, payload: RejectRequest, who: Actor):
        return repairs.reject(*who, ticket_id, payload.reason)

    @app.post(
        "/api/v1/tickets/{ticket_id}/cancel", response_model=Ticket, responses=ERROR_RESPONSES
    )
    def cancel(ticket_id: str, payload: CancelRequest, who: Actor):
        return repairs.cancel(*who, ticket_id, payload.reason)

    @app.post(
        "/api/v1/tickets/{ticket_id}/rating", response_model=Ticket, responses=ERROR_RESPONSES
    )
    def rate(ticket_id: str, payload: RatingRequest, who: Actor):
        return repairs.rate(*who, ticket_id, payload.rating, payload.comment)

    @app.post(
        "/api/v1/tickets/{ticket_id}/followup",
        status_code=201,
        response_model=Ticket,
        responses=ERROR_RESPONSES,
    )
    def followup(ticket_id: str, payload: FollowupRequest, who: Actor):
        return repairs.followup(*who, ticket_id, payload.description)

    @app.post("/api/v1/maintenance/sweep", responses=ERROR_RESPONSES)
    def sweep(who: Actor):
        user, caps = who
        if "admin" not in caps:
            raise Error(403, "PERMISSION_DENIED", "Only administrators run the sweep.")
        return repairs.sweep()

    @app.get("/health/live")
    def live():
        return {"status": "ok"}

    @app.get("/health/ready")
    def ready():
        with engine.connect() as connection:
            connection.execute(text("SELECT 1 FROM m3.tickets LIMIT 1"))
        return {"status": "ok"}

    return app
