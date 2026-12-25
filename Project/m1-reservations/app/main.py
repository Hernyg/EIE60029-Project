import logging
import threading
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Annotated

import httpx
from fastapi import Depends, FastAPI, Header, Path, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from pydantic import AwareDatetime
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from app.attendance import Attendance
from app.bans import Bans
from app.bookings import Bookings
from app.clients import DirectoryClient
from app.errors import Error
from app.notifications import Notifications
from app.operations import list_room_reservations
from app.restrictions import SOURCES, Restrictions
from app.schemas import (
    ERROR_RESPONSES,
    Availability,
    Booking,
    BookingList,
    BookingRequest,
    CheckInRequest,
    OperationsReservations,
    OutletType,
    RebookingRequest,
    RestrictionRequest,
    RoomCode,
    Seat,
    Standing,
)
from app.settings import Settings

STATUS_FILTER = Query(pattern="^(upcoming|checked_in|completed|cancelled|no_show)$")
logger = logging.getLogger(__name__)
SOURCE_PATH = "{source_module}/{source_record_id}"


def create_app(settings=None, clock=None, http=None):
    """`http` lets tests route the real D client through a controllable transport."""
    settings = settings or Settings()
    clock = clock or (lambda: datetime.now(UTC))
    owns_http = http is None
    http = http or httpx.Client(timeout=settings.http_timeout_seconds)
    engine = create_engine(
        settings.database_url, pool_pre_ping=True, connect_args={"connect_timeout": 3}
    )
    directory = DirectoryClient(settings.d_base_url, http, settings.d_service_token)
    bans = Bans(engine, settings, clock)
    bookings = Bookings(engine, settings, clock, directory, bans)
    restrictions = Restrictions(engine, settings, clock)
    attendance = Attendance(engine, settings, clock, bookings, bans)
    notifications = Notifications(engine, settings, clock)

    @asynccontextmanager
    async def lifespan(app):
        stop = threading.Event()
        workers = []
        if settings.sweep_seconds:

            def loop():
                # Run at once on start-up, so no-shows missed during an outage are settled
                # before M2 or M3 see them as conflicts, then every interval.
                while True:
                    try:
                        attendance.sweep()
                    except Exception as exc:
                        # No connection strings, user data or credentials in logs.
                        logger.error("M1 sweep failed (%s); retrying.", type(exc).__name__)
                    if stop.wait(settings.sweep_seconds):
                        break

            workers.append(threading.Thread(target=loop, name="m1-sweep", daemon=True))
        if settings.notification_poll_seconds:
            workers.append(
                threading.Thread(
                    target=notifications.run,
                    args=(stop, http),
                    name="m1-notifications",
                    daemon=True,
                )
            )
        for worker in workers:
            worker.start()
        try:
            yield
        finally:
            stop.set()
            for worker in workers:
                worker.join()
            if owns_http:
                http.close()
            engine.dispose()

    app = FastAPI(
        title="Campus M1 reservations service",
        version="0.1.0",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
    )
    app.state.bookings, app.state.restrictions = bookings, restrictions
    app.state.attendance = attendance
    app.state.notifications = notifications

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

    # ---- callers -------------------------------------------------------------------------
    def user(request: Request):
        # Bearer credentials only, verified by D on every request: no cookies, so no CSRF.
        return bookings.authenticate(request.headers.get("authorization"))

    User = Annotated[dict, Depends(user)]

    def service(request: Request):
        return restrictions.caller(request.headers.get("authorization"))

    def acting_user(x_acting_user: Annotated[str, Header(min_length=1, max_length=64)]):
        return x_acting_user

    # ---- student / teacher API -----------------------------------------------------------
    @app.get("/api/v1/availability", response_model=Availability, responses=ERROR_RESPONSES)
    def availability(
        who: User,
        starts_at: AwareDatetime,
        ends_at: AwareDatetime,
        room_id: Annotated[str | None, Query(max_length=64)] = None,
        outlet_type: OutletType | None = None,
    ):
        return bookings.availability(who, room_id, starts_at, ends_at, outlet_type)

    @app.get("/api/v1/rooms/{room_id}/seats", response_model=list[Seat], responses=ERROR_RESPONSES)
    def seats(room_id: str, who: User):
        return bookings.seats(who, room_id)

    @app.post(
        "/api/v1/bookings", status_code=201, response_model=Booking, responses=ERROR_RESPONSES
    )
    def create_booking(
        payload: BookingRequest,
        who: User,
        response: Response,
        idempotency_key: Annotated[str | None, Header(max_length=128)] = None,
    ):
        status, booking = bookings.create(who, payload, idempotency_key)
        response.status_code = status
        return booking

    @app.get("/api/v1/bookings", response_model=BookingList, responses=ERROR_RESPONSES)
    def list_bookings(
        who: User,
        status: Annotated[str | None, STATUS_FILTER] = None,
        limit: Annotated[int, Query(ge=1, le=100)] = 20,
        offset: Annotated[int, Query(ge=0, le=100000)] = 0,
    ):
        items, total = bookings.list(who, status, limit, offset)
        return {"items": items, "total": total, "limit": limit, "offset": offset}

    @app.get("/api/v1/bookings/{booking_id}", response_model=Booking, responses=ERROR_RESPONSES)
    def get_booking(booking_id: str, who: User):
        return bookings.get(who, booking_id)

    @app.post(
        "/api/v1/bookings/{booking_id}/rebook",
        status_code=201,
        response_model=Booking,
        responses={**ERROR_RESPONSES, 200: {"model": Booking}},
    )
    def rebook(
        booking_id: str,
        payload: RebookingRequest,
        who: User,
        response: Response,
        idempotency_key: Annotated[str | None, Header(max_length=128)] = None,
    ):
        previous = bookings.get(who, booking_id)
        request = BookingRequest(
            seat_id=previous["seat_id"], starts_at=payload.starts_at, ends_at=payload.ends_at
        )
        status, booking = bookings.create(who, request, idempotency_key)
        response.status_code = status
        return booking

    @app.post(
        "/api/v1/bookings/{booking_id}/cancel", response_model=Booking, responses=ERROR_RESPONSES
    )
    def cancel_booking(booking_id: str, who: User):
        return bookings.cancel(who, booking_id)

    # ---- attendance (EIE-72: M1-R05, M1-R06, M1-R07) -------------------------------------
    @app.post(
        "/api/v1/bookings/{booking_id}/check-in",
        response_model=Booking,
        responses=ERROR_RESPONSES,
    )
    def check_in(booking_id: str, payload: CheckInRequest, who: User):
        return attendance.check_in(who, booking_id, payload.code)

    @app.post(
        "/api/v1/bookings/{booking_id}/checkout", response_model=Booking, responses=ERROR_RESPONSES
    )
    def checkout(booking_id: str, who: User):
        return attendance.checkout(who, booking_id)

    @app.get(
        "/api/v1/rooms/{room_id}/check-in-code", response_model=RoomCode, responses=ERROR_RESPONSES
    )
    def room_code(room_id: str, who: User):
        return attendance.code_for_display(who, room_id)

    @app.get("/api/v1/me/standing", response_model=Standing, responses=ERROR_RESPONSES)
    def standing(who: User):
        return {**bans.standing(who), "allowance": bookings.allowance(who)}

    @app.post("/api/v1/maintenance/sweep", responses=ERROR_RESPONSES)
    def run_sweep(who: User):
        if "administrator" not in who["roles"]:
            raise Error(403, "PERMISSION_DENIED", "Only administrators run the sweep.")
        return attendance.sweep()

    @app.get(
        "/api/v1/operations/rooms/{room_id}/reservations",
        response_model=OperationsReservations,
        responses=ERROR_RESPONSES,
    )
    def operations_reservations(
        room_id: Annotated[str, Path(max_length=64)],
        who: User,
        starts_at: AwareDatetime,
        ends_at: AwareDatetime,
        limit: Annotated[int, Query(ge=1, le=100)] = 50,
        offset: Annotated[int, Query(ge=0, le=100000)] = 0,
    ):
        return list_room_reservations(bookings, who, room_id, starts_at, ends_at, limit, offset)

    # ---- M2 / M3 restriction API (contract proposal sections 2.1-2.4) ----------------------
    @app.get("/api/v1/rooms/{room_id}/conflicts", responses=ERROR_RESPONSES)
    def conflicts(
        room_id: str,
        starts_at: AwareDatetime,
        caller: Annotated[str, Depends(service)],
        ends_at: AwareDatetime | None = None,
    ):
        return restrictions.preview(room_id, starts_at, ends_at)

    @app.put(f"/api/v1/restrictions/{SOURCE_PATH}", responses=ERROR_RESPONSES)
    def create_restriction(
        source_module: str,
        source_record_id: Annotated[str, Path(min_length=1, max_length=64)],
        payload: RestrictionRequest,
        request: Request,
        actor: Annotated[str, Depends(acting_user)],
    ):
        restrictions.authorize(request.headers.get("authorization"), source_module)
        status, body = restrictions.create(source_module, source_record_id, payload, actor)
        return JSONResponse(status_code=status, content=body)

    @app.delete(f"/api/v1/restrictions/{SOURCE_PATH}", status_code=204, responses=ERROR_RESPONSES)
    def release_restriction(
        source_module: str,
        source_record_id: str,
        request: Request,
        actor: Annotated[str, Depends(acting_user)],
        reason: Annotated[str | None, Query(max_length=32)] = None,
    ):
        restrictions.authorize(request.headers.get("authorization"), source_module)
        restrictions.release(source_module, source_record_id, reason, actor)
        return Response(status_code=204)

    @app.get(f"/api/v1/restrictions/{SOURCE_PATH}", responses=ERROR_RESPONSES)
    def restriction_status(source_module: str, source_record_id: str, request: Request):
        restrictions.authorize(request.headers.get("authorization"), source_module)
        return restrictions.status(source_module, source_record_id)

    @app.get("/health/live")
    def live():
        return {"status": "ok"}

    @app.get("/health/ready")
    def ready():
        with engine.connect() as connection:
            connection.execute(text("SELECT 1 FROM m1.bookings LIMIT 1"))
        return {"status": "ok", "restriction_sources": list(SOURCES)}

    return app
