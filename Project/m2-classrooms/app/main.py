import logging
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Annotated

import anyio
import httpx
from fastapi import Depends, FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints, model_validator
from sqlalchemy import create_engine, select
from sqlalchemy.exc import SQLAlchemyError

from app.applications import ApplicationForbidden, ApplicationRequest
from app.clients import DIdentity, M1Gateway, RoomPolicy, UnavailableRoomPolicy
from app.d_calendar import DWorkingHoursDeadline
from app.d_policy import DRoomPolicy
from app.deadlines import DEVELOPMENT_STAGE_DEADLINE, DeadlineCalculator
from app.errors import Problem
from app.repair_auth import COORDINATION_PREFIX, M3ServiceAuthorizer
from app.repair_coordination import CancellationRequest, RepairCoordination
from app.settings import Settings
from app.store import applications
from app.workflow import Workflow

logger = logging.getLogger(__name__)
RoomId = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
NonblankText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Stage = Annotated[int, Field(strict=True, ge=1, le=2)]


class Submission(BaseModel):
    model_config = ConfigDict(extra="forbid")
    room_id: RoomId
    starts_at: AwareDatetime
    ends_at: AwareDatetime
    purpose: NonblankText

    @model_validator(mode="after")
    def validate_period(self):
        if self.ends_at <= self.starts_at:
            raise ValueError("End time must be after start time.")
        return self


class Edit(Submission):
    expected_version: Annotated[int, Field(strict=True, ge=1)]


class Withdrawal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_version: Annotated[int, Field(strict=True, ge=1)] | None = None


class Approval(Withdrawal):
    stage: Stage


class Rejection(Approval):
    reason: NonblankText


class ApplicationView(BaseModel):
    version: int
    application_id: str
    applicant_id: str
    room_id: str
    starts_at: datetime
    ends_at: datetime
    purpose: str
    status: str
    rejection_reason: str | None
    created_at: datetime
    updated_at: datetime
    stage_deadline: datetime | None
    approval_attempt_id: str | None
    pending_action: str | None


class ApplicationEvent(BaseModel):
    id: int
    application_id: str
    application_version: int | None
    at: datetime
    actor_id: str
    action: str
    previous_status: str | None
    status: str
    approval_attempt_id: str | None
    reason: str | None
    field_changes: dict[str, dict[str, str]] | None


class ApplicationEventPage(BaseModel):
    items: list[ApplicationEvent]
    total: int
    limit: int
    offset: int


class ApplicationPage(BaseModel):
    items: list[ApplicationView]
    total: int
    limit: int
    offset: int


def problem_response(status, code, message):
    headers = {"Cache-Control": "no-store"}
    if status == 401:
        headers["WWW-Authenticate"] = "Bearer"
    return JSONResponse(
        {"error": {"code": code, "message": message}},
        status_code=status,
        headers=headers,
    )


def create_app(
    settings=None,
    *,
    policy: RoomPolicy | None = None,
    repair_authorizer=None,
    transport=None,
    clock=None,
    deadline_calculator: DeadlineCalculator | None = None,
):
    settings = settings or Settings()
    clock = clock or (lambda: datetime.now(UTC))
    engine = create_engine(settings.database_url, pool_pre_ping=True)
    if engine.dialect.name != "postgresql":
        raise ValueError("M2 requires PostgreSQL.")
    client = httpx.Client(transport=transport, timeout=settings.http_timeout_seconds)
    identity = DIdentity(client, settings.d_base_url)

    def gateway(record_id=None):
        return M1Gateway(
            client,
            settings.m1_base_url,
            settings.m1_service_token.get_secret_value(),
            record_id,
        )

    if deadline_calculator is None:
        if settings.deadline_mode == "working_hours":
            deadline_calculator = DWorkingHoursDeadline(
                client, settings.d_base_url, settings.d_service_token.get_secret_value()
            )
        else:
            deadline_calculator = DEVELOPMENT_STAGE_DEADLINE

    workflow = Workflow(
        engine,
        clock,
        identity,
        policy
        if policy is not None
        else (
            DRoomPolicy(client, settings.d_base_url, settings.d_service_token.get_secret_value())
            if settings.d_service_token.get_secret_value()
            else UnavailableRoomPolicy()
        ),
        gateway,
        settings.timeout_actor_id,
        deadline_calculator,
    )

    m3_service = M3ServiceAuthorizer(identity, settings.m3_service_token.get_secret_value())
    repair = RepairCoordination(
        workflow,
        repair_authorizer or m3_service,
        settings.coordination_secret.get_secret_value(),
        settings.m1_repair_cancel_supported,
    )

    async def sweep_periodically():
        while True:
            try:
                await anyio.to_thread.run_sync(workflow.sweep)
                await anyio.to_thread.run_sync(repair.sweep)
            except SQLAlchemyError:
                logger.warning("M2 sweep could not access PostgreSQL.")
            await anyio.sleep(settings.sweep_seconds)

    @asynccontextmanager
    async def lifespan(_app):
        try:
            async with anyio.create_task_group() as workers:
                if settings.sweep_seconds:
                    workers.start_soon(sweep_periodically)
                yield
                workers.cancel_scope.cancel()
        finally:
            client.close()
            engine.dispose()

    app = FastAPI(title="Campus Classroom Applications", lifespan=lifespan)
    app.state.engine = engine
    app.state.workflow = workflow
    app.state.repair_coordination = repair
    bearer = HTTPBearer(auto_error=False)

    def current_user(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]):
        if credentials is None or not credentials.credentials:
            raise Problem(401, "UNAUTHENTICATED", "A D bearer session is required.")
        token = credentials.credentials
        return identity.actor(token), token

    User = Annotated[tuple, Depends(current_user)]

    @app.middleware("http")
    async def no_cache(request: Request, call_next):
        if not request.url.path.startswith(COORDINATION_PREFIX + "/") and (
            m3_service.presents_service_token(request)
        ):
            return problem_response(403, "FORBIDDEN", "This service credential is not permitted.")
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(Problem)
    def handle_problem(_request, error):
        return problem_response(error.status, error.code, error.message)

    @app.exception_handler(ApplicationForbidden)
    def handle_forbidden(_request, error):
        return problem_response(403, "FORBIDDEN", str(error))

    @app.exception_handler(RequestValidationError)
    def handle_validation(_request, _error):
        return problem_response(422, "INVALID_REQUEST", "Invalid application request.")

    @app.exception_handler(SQLAlchemyError)
    def handle_database(_request, _error):
        return problem_response(503, "DATABASE_UNAVAILABLE", "M2 persistence is unavailable.")

    @app.get("/health/live")
    def live():
        return {"status": "ok"}

    @app.get("/health/ready")
    def ready():
        with engine.connect() as connection:
            connection.execute(select(applications.c.application_id).limit(1))
        return {"status": "ok"}

    @app.post("/api/v1/applications", response_model=ApplicationView, status_code=201)
    def submit(body: Submission, user: User):
        actor, token = user
        return workflow.submit(actor, token, ApplicationRequest(**body.model_dump()))

    @app.get("/api/v1/applications", response_model=ApplicationPage)
    def list_applications(
        user: User,
        limit: Annotated[int, Query(ge=1, le=100)] = 20,
        offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
        room_id: RoomId | None = None,
        stage: Annotated[int, Query(ge=1, le=2)] | None = None,
        include_completed: bool = False,
    ):
        if (room_id is None) != (stage is None):
            raise Problem(422, "INVALID_REQUEST", "Specify both room_id and stage for a queue.")
        if include_completed and room_id is None:
            raise Problem(422, "INVALID_REQUEST", "Room history requires room_id and stage.")
        return workflow.list(*user, limit, offset, room_id, stage, include_completed)

    @app.get("/api/v1/applications/{application_id}", response_model=ApplicationView)
    def get(application_id: str, user: User):
        return workflow.get(*user, application_id)

    @app.put("/api/v1/applications/{application_id}", response_model=ApplicationView)
    def edit(application_id: str, body: Edit, user: User):
        fields = body.model_dump(exclude={"expected_version"})
        return workflow.edit(
            *user, application_id, ApplicationRequest(**fields), body.expected_version
        )

    @app.get("/api/v1/applications/{application_id}/events", response_model=ApplicationEventPage)
    def history(
        application_id: str,
        user: User,
        limit: Annotated[int, Query(ge=1, le=100)] = 20,
        offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
    ):
        return workflow.history(*user, application_id, limit, offset)

    @app.post("/api/v1/applications/{application_id}/approve", response_model=ApplicationView)
    def approve(application_id: str, body: Approval, user: User):
        return workflow.approve(*user, application_id, body.stage, body.expected_version)

    @app.post("/api/v1/applications/{application_id}/reject", response_model=ApplicationView)
    def reject(application_id: str, body: Rejection, user: User):
        return workflow.reject(
            *user, application_id, body.stage, body.reason, body.expected_version
        )

    @app.post("/api/v1/applications/{application_id}/withdraw", response_model=ApplicationView)
    def withdraw(application_id: str, user: User, body: Withdrawal | None = None):
        return workflow.withdraw(user[0], application_id, body.expected_version if body else None)

    @app.get("/api/v1/repair-coordination/conflicts")
    def repair_conflicts(
        request: Request,
        ticket_id: Annotated[str, StringConstraints(min_length=1, max_length=64)],
        room_id: RoomId,
        starts_at: AwareDatetime,
        ends_at: AwareDatetime | None = None,
        limit: Annotated[int, Query(ge=1, le=100)] = 20,
        offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
        expected_conflict_token: str | None = None,
    ):
        if ends_at is not None and ends_at <= starts_at:
            raise Problem(422, "INVALID_REQUEST", "Invalid protected interval.")
        return repair.conflicts(
            request,
            ticket_id,
            room_id,
            starts_at,
            ends_at,
            limit,
            offset,
            expected_conflict_token,
        )

    @app.post("/api/v1/repair-coordination/cancellations/{operation_id}")
    def repair_cancel(
        operation_id: Annotated[str, StringConstraints(min_length=1, max_length=64)],
        body: CancellationRequest,
        request: Request,
    ):
        return repair.create(request, operation_id, body)

    @app.get("/api/v1/repair-coordination/cancellations/{operation_id}")
    def repair_result(
        operation_id: Annotated[str, StringConstraints(min_length=1, max_length=64)],
        request: Request,
    ):
        return repair.get(request, operation_id)

    return app
