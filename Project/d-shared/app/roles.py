from typing import Annotated

from fastapi import Depends, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text

from app.access import require_permission
from app.errors import Error
from app.schemas import ERROR_RESPONSES, ErrorResult
from app.shared_events import Identifier

ROLE_ERRORS = {**ERROR_RESPONSES, 404: {"model": ErrorResult}, 409: {"model": ErrorResult}}


class RolePermissions(BaseModel):
    model_config = ConfigDict(extra="forbid")

    permissions: Annotated[set[Identifier], Field(max_length=100)]


class RoleWrite(RolePermissions):
    id: Identifier


class CustomRole(BaseModel):
    id: str
    permissions: list[str]


class RolePage(BaseModel):
    items: list[CustomRole]
    limit: int
    offset: int


def require_delegable(user, requested):
    if not set(requested) <= set(user["permissions"]):
        raise Error(403, "PERMISSION_DENIED", "A role can contain only permissions you hold.")


def lock_custom_role(connection, role_id, user):
    connection.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:role_id, 23))"), {"role_id": role_id}
    )
    if not connection.execute(
        text("SELECT 1 FROM d.roles WHERE id=:role_id AND custom"), {"role_id": role_id}
    ).first():
        raise Error(404, "ROLE_NOT_FOUND", "Custom role unavailable.")
    existing = connection.execute(
        text("SELECT permission_id FROM d.role_permissions WHERE role_id=:role_id"),
        {"role_id": role_id},
    ).scalars()
    require_delegable(user, existing)


def set_role_permissions(connection, role_id, values):
    if values:
        connection.execute(
            text("INSERT INTO d.role_permissions VALUES (:role_id, :permission_id)"),
            [{"role_id": role_id, "permission_id": value} for value in values],
        )


def register_role_routes(app, database, authenticate, csrf_guard, audit):
    def role_reader(user=Depends(authenticate)):
        require_permission(user, "rbac.roles.manage")
        return user

    def manager(request: Request, user=Depends(role_reader)):
        csrf_guard(request)
        return user

    @app.get("/api/v1/admin/roles", response_model=RolePage, responses=ROLE_ERRORS)
    def custom_roles(
        limit: Annotated[int, Query(ge=1, le=100)] = 20,
        offset: Annotated[int, Query(ge=0, le=100000)] = 0,
        user=Depends(role_reader),
        connection=Depends(database),
    ):
        rows = connection.execute(
            text("""SELECT r.id,
                      COALESCE(array_agg(p.permission_id ORDER BY p.permission_id)
                               FILTER (WHERE p.permission_id IS NOT NULL), ARRAY[]::text[])
                        AS permissions
                    FROM d.roles r LEFT JOIN d.role_permissions p ON p.role_id=r.id
                    WHERE r.custom GROUP BY r.id ORDER BY r.id LIMIT :limit OFFSET :offset"""),
            {"limit": limit, "offset": offset},
        ).mappings()
        return {"items": [dict(row) for row in rows], "limit": limit, "offset": offset}

    @app.post(
        "/api/v1/admin/roles", status_code=201, response_model=CustomRole, responses=ROLE_ERRORS
    )
    def create_role(data: RoleWrite, user=Depends(manager), connection=Depends(database)):
        require_delegable(user, data.permissions)
        created = connection.execute(
            text("""INSERT INTO d.roles (id, custom) VALUES (:id, true)
                    ON CONFLICT (id) DO NOTHING RETURNING id"""),
            {"id": data.id},
        ).first()
        if created is None:
            raise Error(409, "ROLE_ID_CONFLICT", "That role ID is already in use.")
        set_role_permissions(connection, data.id, data.permissions)
        audit(connection, user["id"], "rbac.role.create", "success")
        connection.commit()
        return {"id": data.id, "permissions": sorted(data.permissions)}

    @app.put(
        "/api/v1/admin/roles/{role_id}/permissions",
        response_model=CustomRole,
        responses=ROLE_ERRORS,
    )
    def update_permissions(
        role_id: str, data: RolePermissions, user=Depends(manager), connection=Depends(database)
    ):
        lock_custom_role(connection, role_id, user)
        require_delegable(user, data.permissions)
        connection.execute(
            text("DELETE FROM d.role_permissions WHERE role_id=:role_id"), {"role_id": role_id}
        )
        set_role_permissions(connection, role_id, data.permissions)
        audit(connection, user["id"], "rbac.role.permissions.update", "success")
        connection.commit()
        return {"id": role_id, "permissions": sorted(data.permissions)}

    @app.put(
        "/api/v1/admin/roles/{role_id}/members/{user_id}", status_code=204, responses=ROLE_ERRORS
    )
    def add_member(role_id: str, user_id: str, user=Depends(manager), connection=Depends(database)):
        lock_custom_role(connection, role_id, user)
        if not connection.execute(
            text("SELECT 1 FROM d.users WHERE id=:user_id AND active"), {"user_id": user_id}
        ).first():
            raise Error(404, "USER_NOT_FOUND", "User unavailable.")
        inserted = connection.execute(
            text("""INSERT INTO d.user_roles VALUES (:user_id, :role_id)
                    ON CONFLICT DO NOTHING RETURNING user_id"""),
            {"user_id": user_id, "role_id": role_id},
        ).first()
        if inserted:
            audit(connection, user["id"], "rbac.role.member.add", "success")
        connection.commit()

    @app.delete(
        "/api/v1/admin/roles/{role_id}/members/{user_id}", status_code=204, responses=ROLE_ERRORS
    )
    def remove_member(
        role_id: str, user_id: str, user=Depends(manager), connection=Depends(database)
    ):
        lock_custom_role(connection, role_id, user)
        removed = connection.execute(
            text("""DELETE FROM d.user_roles WHERE role_id=:role_id AND user_id=:user_id
                    RETURNING user_id"""),
            {"user_id": user_id, "role_id": role_id},
        ).first()
        if removed:
            audit(connection, user["id"], "rbac.role.member.remove", "success")
        connection.commit()
