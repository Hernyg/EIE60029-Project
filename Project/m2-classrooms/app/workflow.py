import logging
from dataclasses import replace
from uuid import uuid4

from sqlalchemy import func, or_, select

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
    def __init__(self, actor, policy, application):
        self.actor, self.policy, self.application = actor, policy, application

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
            and self.policy.can_decide(self.actor, room_id, stage) is True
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
        levels = self.policy.approval_levels(self.actor, room_id)
        if type(levels) is not int or levels not in (1, 2):
            raise Problem(503, "ROOM_POLICY_UNAVAILABLE", "Invalid room approval policy.")
        return levels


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

    def service(self, repository, actor, application):
        identity = ScopedIdentity(actor, self.policy, application)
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
            self.service(repository, actor, request).submit(actor.id, request)
            self.identity.check_room(token, request)
            self.gateway().check_repairs(request)
            return repository.row

    def get(self, actor, application_id):
        with self.engine.connect() as connection:
            row = fetch(connection, application_id)
        if row is None:
            raise not_found()
        if row["applicant_id"] == actor.id:
            return row
        if row["status"] in PENDING:
            stage = PENDING.index(row["status"]) + 1
            if self.policy.can_decide(actor, row["room_id"], stage) is True:
                return row
        raise not_found()

    def history(self, actor, application_id, limit, offset):
        with self.engine.connect() as connection:
            application = fetch(connection, application_id)
            if application is None:
                raise not_found()
            if application["applicant_id"] != actor.id:
                status = application["status"]
                if status not in PENDING or not self.policy.can_decide(
                    actor, application["room_id"], PENDING.index(status) + 1
                ):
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
        return {"items": items, "total": total, "limit": limit, "offset": offset}

    def list(self, actor, limit, offset, room_id, stage):
        if room_id is None:
            visible = applications.c.applicant_id == actor.id
        else:
            if self.policy.can_decide(actor, room_id, stage) is not True:
                raise ApplicationForbidden("The room's approval queue is unavailable to this user.")
            visible = (
                (applications.c.room_id == room_id)
                & (applications.c.status == PENDING[stage - 1])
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

    def approve(self, actor, token, application_id, stage, expected_version=None):
        self.expire(application_id, actor=actor, stage=stage)
        with self.engine.begin() as connection:
            repository = self.locked(connection, application_id, actor.id)
            application = self.decision_application(
                repository, actor, stage, expected_version=expected_version
            )
            service = self.service(repository, actor, application)
            final = service.is_final_approval(actor.id, application)
            if not final:
                if repository.row["approval_attempt_id"]:
                    raise conflict("The stored stages conflict with a final approval attempt.")
                service.apply_approval(actor.id, application, final=False)
                return repository.row

            if repository.row["approval_attempt_id"] is None:
                repository.change(approval_attempt_id=uuid4().hex, attempt_actor_id=actor.id)
                repository.audit("approval_attempt_started", application.status)
            elif repository.row["attempt_actor_id"] != actor.id:
                raise conflict("Another approver started the final approval attempt.")

        # Commit the attempt ID before any network write, then lock again to serialize it
        # against rejection, withdrawal, and the expiry worker.
        with self.engine.begin() as connection:
            repository = self.locked(connection, application_id, actor.id)
            application = self.decision_application(repository, actor, stage)
            service = self.service(repository, actor, application)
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

    def decision_application(self, repository, actor, stage, *, action=None, expected_version=None):
        row = repository.row
        if not ScopedIdentity(actor, self.policy, to_application(row)).is_approver_authorized(
            actor.id, row["room_id"], stage
        ):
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

    def reject(self, actor, application_id, stage, reason, expected_version=None):
        self.expire(application_id, actor=actor, stage=stage)
        with self.engine.begin() as connection:
            repository = self.locked(connection, application_id, actor.id)
            application = self.decision_application(
                repository, actor, stage, action="rejected", expected_version=expected_version
            )
            rejected = self.service(repository, actor, application).rejection(
                actor.id, application, reason
            )
            if self.plan_terminal(repository, rejected):
                return repository.row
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
            if self.plan_terminal(repository, replace(application, status="withdrawn")):
                return repository.row
        return self.finish_terminal(application_id, "withdrawn")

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

    def expire(self, application_id, *, actor=None, stage=None):
        with self.engine.begin() as connection:
            row = fetch(connection, application_id, lock=True)
            now = self.clock()
            if row is None or row["stage_deadline"] is None or row["stage_deadline"] > now:
                return
            if actor is not None:
                if stage is None and row["applicant_id"] != actor.id:
                    raise not_found()
                if stage is not None and not ScopedIdentity(
                    actor, self.policy, to_application(row)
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
