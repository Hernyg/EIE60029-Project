import logging
from dataclasses import replace
from datetime import UTC
from uuid import uuid4

from sqlalchemy import any_, func, literal, or_, select

from app.applications import ApplicationForbidden, ApplicationService, ClassroomApplication
from app.deadlines import DEVELOPMENT_STAGE_DEADLINE, DeadlineCalculator
from app.errors import Problem
from app.store import PENDING, Repository, applications, events, fetch, to_application

logger = logging.getLogger(__name__)
RELEASE_REASONS = {
    "rejected": "M2_REJECTED",
    "withdrawn": "M2_WITHDRAWN",
    "expired": "M2_TIMEOUT",
    "repair_cancelled": "M2_REPAIR_CANCELLED",
}


def not_found():
    return Problem(404, "APPLICATION_NOT_FOUND", "Application not found.")


def conflict(message):
    return Problem(409, "INVALID_TRANSITION", message)


class StageExpired(Problem):
    def __init__(self):
        super().__init__(409, "INVALID_TRANSITION", "The approval stage expired.")


def require_version(row, expected_version):
    if expected_version is not None and expected_version != row["version"]:
        raise Problem(409, "STALE_APPLICATION", "Reload the application before continuing.")


def require_withdrawal_version(row, expected_version, actor_id):
    # A persisted withdrawal intent advances the version once. The same applicant may
    # replay that exact version after an uncertain M1 release without planning a new action.
    if (
        row["pending_action"] == "withdrawn"
        and row["action_actor_id"] == actor_id
        and expected_version == row["version"] - 1
    ):
        return
    require_version(row, expected_version)


class ScopedIdentity:
    def __init__(self, actor, token, policy, application):
        self.actor, self.token, self.policy, self.application = actor, token, policy, application

    def is_teacher_authorized(self, actor_id, room_id):
        return (
            actor_id == self.actor.id
            and room_id == self.application.room_id
            and "teacher" in self.actor.roles
            and self.policy.can_submit(self.actor, self.application) is True
        )

    def is_approver_authorized(self, actor_id, room_id, stage):
        return (
            actor_id == self.actor.id
            and actor_id != self.application.applicant_id
            and self.policy.can_decide(self.actor, self.token, room_id, stage) is True
        )

    def approval_levels(self, room_id):
        if isinstance(self.application, ClassroomApplication):
            stages = self.application.required_stages
            if stages not in ([1], [1, 2]):
                raise Problem(
                    503,
                    "APPROVAL_STAGES_UNAVAILABLE",
                    "The application's approval stages have not been verified.",
                )
            if self.application.status == "pending_level_2" and stages != [1, 2]:
                raise Problem(
                    503,
                    "APPROVAL_STAGES_UNAVAILABLE",
                    "The application's approval stages are inconsistent.",
                )
            return len(stages)
        raise Problem(503, "ROOM_POLICY_UNAVAILABLE", "Approval stages were not snapshotted.")

    def approval_snapshot(self, room_id):
        return self.policy.approval_snapshot(room_id)


class Workflow:
    def __init__(
        self,
        engine,
        clock,
        identity,
        policy,
        gateway,
        timeout_actor_id,
        deadline_calculator: DeadlineCalculator = DEVELOPMENT_STAGE_DEADLINE,
    ):
        self.engine, self.clock, self.identity = engine, clock, identity
        self.policy, self.gateway, self.timeout_actor_id = policy, gateway, timeout_actor_id
        self.deadline_calculator = deadline_calculator

    def service(self, repository, actor, token, application):
        identity = ScopedIdentity(actor, token, self.policy, application)
        record_id = repository.row["approval_attempt_id"] if repository.row else None
        return ApplicationService(repository, identity, identity, self.gateway(record_id))

    def submit(self, actor, token, request):
        with self.engine.begin() as connection:
            repository = Repository(
                connection,
                self.clock(),
                actor.id,
                deadline_calculator=self.deadline_calculator,
            )
            self.service(repository, actor, token, request).submit(actor.id, request)
            self.identity.check_room(token, request)
            self.gateway().check_repairs(request)
            return repository.row

    def can_read(self, actor, token, row):
        """Applicants, and approvers currently assigned to any stage the request requires."""
        if row["applicant_id"] == actor.id:
            return True
        stages = row["required_stages"]
        if stages not in ([1], [1, 2]):
            # Historical rows have no verified approval scope.
            return False
        # D answers from the live assignment, so revocation removes access immediately.
        return any(
            self.policy.can_decide(actor, token, row["room_id"], stage) is True for stage in stages
        )

    def get(self, actor, token, application_id):
        with self.engine.connect() as connection:
            row = fetch(connection, application_id)
        if row is None or not self.can_read(actor, token, row):
            raise not_found()
        return row

    def history(self, actor, token, application_id, limit, offset):
        with self.engine.connect() as connection:
            application = fetch(connection, application_id)
            if application is None or not self.can_read(actor, token, application):
                raise not_found()
            scope = events.c.application_id == application_id
            items = (
                connection.execute(
                    select(events).where(scope).order_by(events.c.id).limit(limit).offset(offset)
                )
                .mappings()
                .all()
            )
            total = connection.scalar(select(func.count()).select_from(events).where(scope))
        if application["applicant_id"] != actor.id:
            # Prior purpose text and superseded room/time requests are private to
            # the applicant; live approver authority still permits decision history.
            items = [{**item, "field_changes": None} for item in items]
        return {"items": items, "total": total, "limit": limit, "offset": offset}

    def list(self, actor, token, limit, offset, room_id, stage, include_completed=False):
        if room_id is None:
            visible = applications.c.applicant_id == actor.id
        else:
            if self.policy.can_decide(actor, token, room_id, stage) is not True:
                raise ApplicationForbidden("The room's approval queue is unavailable to this user.")
            # Unknown historical stages cannot establish approver read scope.
            in_stage = literal(stage) == any_(applications.c.required_stages)
            if not include_completed:
                in_stage &= applications.c.status == PENDING[stage - 1]
            visible = (
                (applications.c.room_id == room_id)
                & in_stage
                & (applications.c.applicant_id != actor.id)
            )
        with self.engine.connect() as connection:
            items = (
                connection.execute(
                    select(applications)
                    .where(visible)
                    .order_by(applications.c.created_at.desc(), applications.c.application_id)
                    .limit(limit)
                    .offset(offset)
                )
                .mappings()
                .all()
            )
            total = connection.scalar(select(func.count()).select_from(applications).where(visible))
        if room_id is not None:
            for row in items:
                # Recheck the requested stage for each item. Revocation during pagination
                # fails the entire response rather than returning a partly authorized page.
                if self.policy.can_decide(actor, token, row["room_id"], stage) is not True:
                    raise ApplicationForbidden(
                        "The room's approval queue is unavailable to this user."
                    )
        return {"items": items, "total": total, "limit": limit, "offset": offset}

    def locked(self, connection, application_id, actor_id):
        row = fetch(connection, application_id, lock=True)
        if row is None:
            raise not_found()
        return Repository(
            connection,
            self.clock(),
            actor_id,
            row,
            deadline_calculator=self.deadline_calculator,
        )

    def require_open_stage(self, repository):
        """Re-read the clock at the transition; authority checks may outlast the deadline."""
        now = self.clock()
        if now >= repository.row["stage_deadline"]:
            raise StageExpired()
        # The next stage's deadline and audit time start when the transition is recorded.
        repository.now = now

    def expire_after(self, application_id, error):
        # The rejected transition rolled back; record the expiry the late decision observed.
        try:
            self.expire(application_id)
        except Problem as deferred:
            # A durable expiry intent remains for the sweep, e.g. while M1 is unavailable.
            logger.warning("M2 expiry deferred for %s (%s)", application_id, deferred.code)
        raise error

    def approve(self, actor, token, application_id, stage, expected_version=None):
        self.expire(application_id, actor=actor, token=token, stage=stage)
        try:
            with self.engine.begin() as connection:
                repository = self.locked(connection, application_id, actor.id)
                application = self.decision_application(
                    repository, actor, token, stage, expected_version=expected_version
                )
                service = self.service(repository, actor, token, application)
                final = service.is_final_approval(actor.id, application)
                if not final:
                    if repository.row["approval_attempt_id"]:
                        raise conflict("The stored stages conflict with a final approval attempt.")
                    self.require_open_stage(repository)
                    service.apply_approval(actor.id, application, final=False)
                    return repository.row

                self.require_open_stage(repository)
                if repository.row["approval_attempt_id"] is None:
                    repository.change(approval_attempt_id=uuid4().hex, attempt_actor_id=actor.id)
                    repository.audit("approval_attempt_started", application.status)
                elif repository.row["attempt_actor_id"] != actor.id:
                    raise conflict("Another approver started the final approval attempt.")
        except StageExpired as error:
            self.expire_after(application_id, error)

        # Commit the attempt ID before any network write, then lock again to serialize it
        # against rejection, withdrawal, and the expiry worker.
        with self.engine.begin() as connection:
            repository = self.locked(connection, application_id, actor.id)
            application = self.decision_application(repository, actor, token, stage)
            service = self.service(repository, actor, token, application)
            if not service.is_final_approval(actor.id, application):
                raise conflict("The stored stages conflict with a final approval attempt.")
            self.identity.check_room(token, application)
            deadline = repository.row["stage_deadline"]
            if self.clock() >= deadline:
                raise conflict("The approval stage expired.")
            try:
                service.apply_approval(actor.id, application, final=True)
            except Problem as error:
                repository.audit("approval_attempt_failed", application.status, error.code)
                failure = error
            else:
                if self.clock() >= deadline:
                    # Roll back the local approval. The durable attempt lets expiry fence M1.
                    raise conflict("The approval stage expired.")
                return repository.row
        raise failure

    def decision_application(
        self, repository, actor, token, stage, *, action=None, expected_version=None
    ):
        row = repository.row
        if not ScopedIdentity(
            actor, token, self.policy, to_application(row)
        ).is_approver_authorized(actor.id, row["room_id"], stage):
            raise ApplicationForbidden("User is not authorized to decide at this stage.")
        require_version(row, expected_version)
        if row["status"] != PENDING[stage - 1] or row["stage_deadline"] <= repository.now:
            raise conflict("The application is not awaiting a decision at this stage.")
        if row["pending_action"] is not None and row["pending_action"] != action:
            raise conflict("A terminal action is already in progress.")
        if row["required_stages"] not in ([1], [1, 2]):
            raise Problem(
                503,
                "APPROVAL_STAGES_UNAVAILABLE",
                "The application's approval stages have not been verified.",
            )
        return to_application(row)

    def reject(self, actor, token, application_id, stage, reason, expected_version=None):
        self.expire(application_id, actor=actor, token=token, stage=stage)
        with self.engine.begin() as connection:
            repository = self.locked(connection, application_id, actor.id)
            application = self.decision_application(
                repository,
                actor,
                token,
                stage,
                action="rejected",
                expected_version=expected_version,
            )
            rejected = self.service(repository, actor, token, application).rejection(
                actor.id, application, reason
            )
            try:
                self.require_open_stage(repository)
            except StageExpired as error:
                failure = error
            else:
                if self.plan_terminal(repository, rejected):
                    return repository.row
                failure = None
        if failure is not None:
            self.expire_after(application_id, failure)
        return self.finish_terminal(application_id, "rejected")

    def withdraw(self, actor, application_id, expected_version=None):
        self.expire(application_id, actor=actor)
        with self.engine.begin() as connection:
            repository = self.locked(connection, application_id, actor.id)
            application = to_application(repository.row)
            if application.applicant_id != actor.id:
                raise not_found()
            if application.status == "withdrawn":
                return repository.row
            if application.status not in (*PENDING, "approved"):
                raise conflict("The application cannot be withdrawn in its current state.")
            deadline = repository.row["stage_deadline"]
            if deadline is not None and deadline <= repository.now:
                raise conflict("The approval stage expired.")
            if self.policy.can_withdraw(actor, application) is not True:
                raise ApplicationForbidden("Withdrawal was not authorized.")
            require_withdrawal_version(repository.row, expected_version, actor.id)
            replaying = (
                repository.row["pending_action"] == "withdrawn"
                and repository.row["action_actor_id"] == actor.id
            )
            if application.status == "approved" and not replaying:
                # Re-read the clock after D's check. A stored intent may finish after the start.
                repository.now = self.clock()
                if repository.now >= application.starts_at:
                    raise Problem(
                        409,
                        "BOOKING_STARTED",
                        "The booking has started and can no longer be withdrawn.",
                    )
            if self.plan_terminal(repository, replace(application, status="withdrawn")):
                return repository.row
        return self.finish_terminal(application_id, "withdrawn")

    def edit(self, actor, token, application_id, request, expected_version):
        self.expire(application_id, actor=actor)
        try:
            with self.engine.begin() as connection:
                repository = self.locked(connection, application_id, actor.id)
                row = repository.row
                if row["applicant_id"] != actor.id:
                    raise not_found()
                require_version(row, expected_version)
                if row["status"] not in PENDING:
                    raise conflict("Only pending applications can be edited.")
                if row["pending_action"] is not None or row["approval_attempt_id"] is not None:
                    # An M1 hold may exist for the current room and time; withdraw instead.
                    raise conflict("A final approval or terminal action is in progress.")
                identity = ScopedIdentity(actor, token, self.policy, request)
                if not identity.is_teacher_authorized(actor.id, request.room_id):
                    raise ApplicationForbidden("User is not authorized to edit this application.")
                restart = (request.room_id, request.starts_at, request.ends_at) != (
                    row["room_id"],
                    row["starts_at"],
                    row["ends_at"],
                )
                if not restart and request.purpose == row["purpose"]:
                    return row
                field_changes = {}
                for field in ("room_id", "starts_at", "ends_at", "purpose"):
                    before, after = row[field], getattr(request, field)
                    if before != after:
                        if field in ("starts_at", "ends_at"):
                            before = before.astimezone(UTC).isoformat()
                            after = after.astimezone(UTC).isoformat()
                        field_changes[field] = {"before": before, "after": after}
                values = {"purpose": request.purpose}
                if restart:
                    # A room or time change is a new request: current policy, stage 1.
                    snapshot = identity.approval_snapshot(request.room_id)
                    self.identity.check_room(token, request)
                    self.gateway().check_repairs(request)
                    self.require_open_stage(repository)
                    values.update(
                        room_id=request.room_id,
                        starts_at=request.starts_at,
                        ends_at=request.ends_at,
                        status=PENDING[0],
                        required_stages=list(snapshot.required_stages),
                        policy_revision=snapshot.policy_revision,
                        stage_deadline=repository.stage_deadline(),
                    )
                else:
                    self.require_open_stage(repository)
                repository.change(**values)
                repository.audit(
                    "edited_restarted" if restart else "edited",
                    row["status"],
                    field_changes=field_changes,
                )
                return repository.row
        except StageExpired as error:
            self.expire_after(application_id, error)

    @staticmethod
    def plan_terminal(repository, result):
        row = repository.row
        if row["pending_action"]:
            if (
                row["pending_action"] != result.status
                or row["action_reason"] != result.rejection_reason
                or row["action_actor_id"] != repository.actor_id
            ):
                raise conflict("A terminal action is already in progress.")
            return False
        if row["approval_attempt_id"] is None:
            repository.save(result)
            return True
        repository.change(
            pending_action=result.status,
            action_actor_id=repository.actor_id,
            action_reason=result.rejection_reason,
        )
        repository.audit(result.status + "_requested", row["status"], result.rejection_reason)
        return False

    def finish_terminal(self, application_id, target):
        with self.engine.begin() as connection:
            repository = self.locked(connection, application_id, self.timeout_actor_id)
            row = repository.row
            if row["status"] == target:
                return row
            if row["pending_action"] != target:
                raise conflict("The terminal action changed before it completed.")
            repository.actor_id = row["action_actor_id"]
            self.gateway(row["approval_attempt_id"]).release(
                actor_id=repository.actor_id, reason=RELEASE_REASONS[target]
            )
            repository.save(
                replace(
                    to_application(row),
                    status=target,
                    rejection_reason=row["action_reason"] if target == "rejected" else None,
                )
            )
            return repository.row

    def expire(self, application_id, *, actor=None, token=None, stage=None):
        with self.engine.begin() as connection:
            row = fetch(connection, application_id, lock=True)
            now = self.clock()
            if row is None or row["stage_deadline"] is None or row["stage_deadline"] > now:
                return
            if actor is not None:
                if stage is None and row["applicant_id"] != actor.id:
                    raise not_found()
                if stage is not None and not ScopedIdentity(
                    actor, token, self.policy, to_application(row)
                ).is_approver_authorized(actor.id, row["room_id"], stage):
                    raise ApplicationForbidden("User is not authorized to decide at this stage.")
            target = row["pending_action"]
            if target == "repair_cancelled":
                # Only repair coordination may complete this intent after checking M3 protection.
                return
            if target is None:
                target = "expired"
                repository = Repository(
                    connection,
                    now,
                    self.timeout_actor_id,
                    row,
                    deadline_calculator=self.deadline_calculator,
                )
                if self.plan_terminal(repository, replace(to_application(row), status=target)):
                    return
        self.finish_terminal(application_id, target)

    def sweep(self):
        with self.engine.connect() as connection:
            candidates = connection.execute(
                select(applications.c.application_id, applications.c.pending_action).where(
                    or_(
                        applications.c.pending_action.is_not(None),
                        applications.c.stage_deadline <= self.clock(),
                    )
                )
            ).all()
        for application_id, pending_action in candidates:
            try:
                if pending_action == "repair_cancelled":
                    continue
                if pending_action:
                    self.finish_terminal(application_id, pending_action)
                else:
                    self.expire(application_id)
            except Problem as error:
                logger.warning(
                    "M2 terminal action deferred for %s (%s)", application_id, error.code
                )
