import json
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import Depends, Query, Request
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StringConstraints, model_validator
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.access import require_permission
from app.errors import Error
from app.schemas import ERROR_RESPONSES, ErrorResult, OpeningInterval, Room, RoomList

Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=128)]
Outlet = Literal["fixed", "none", "power_track"]
Weekday = Literal["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
OpeningHours = dict[Weekday, Annotated[list[OpeningInterval], Field(max_length=1)]]
CATALOGUE_ERRORS = {**ERROR_RESPONSES, 404: {"model": ErrorResult}, 409: {"model": ErrorResult}}
ROOM_COLUMNS = (
    "id, building, number, name, ownership, department_id, opening_hours, booking_modes, active"
)
SEAT_READ = """SELECT s.id, s.room_id, s.number, s.outlet_type, s.active, r.active AS room_active
               FROM d.seats s JOIN d.rooms r ON r.id=s.room_id"""


class RoomLabel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    building: Label
    number: Label
    name: Label


class RoomHours(BaseModel):
    model_config = ConfigDict(extra="forbid")

    opening_hours: OpeningHours

    @model_validator(mode="after")
    def validate_hours(self):
        if any(
            interval.opens >= interval.closes
            for day in self.opening_hours.values()
            for interval in day
        ):
            raise ValueError("Room hours must open before closing")
        return self

    def serialized_hours(self):
        return json.dumps(self.model_dump(mode="json")["opening_hours"])


class RoomRegistration(RoomLabel, RoomHours):
    ownership: Literal["university", "department"]
    department_id: Label | None = None
    booking_modes: Annotated[set[Literal["seat", "whole_room"]], Field(min_length=1)]

    @model_validator(mode="after")
    def validate_ownership(self):
        if (self.ownership == "department") != bool(self.department_id):
            raise ValueError("A department is required only for department-owned rooms")
        return self


class SeatRegistration(BaseModel):
    model_config = ConfigDict(extra="forbid")

    number: Label
    outlet_type: Outlet


class Seat(SeatRegistration):
    id: str
    room_id: str
    active: bool
    room_active: bool


class SeatList(BaseModel):
    items: list[Seat]
    limit: int
    offset: int


class ActiveStatus(BaseModel):
    model_config = ConfigDict(extra="forbid")

    active: StrictBool


def read_room(connection, room_id):
    row = (
        connection.execute(
            text(f"SELECT {ROOM_COLUMNS} FROM d.rooms WHERE id=:room_id"), {"room_id": room_id}
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise Error(404, "ROOM_NOT_FOUND", "Room unavailable.")
    return {**row, "time_zone": "Asia/Shanghai"}


def room_exists(connection, room_id):
    row = connection.execute(
        text("SELECT active FROM d.rooms WHERE id=:room_id"), {"room_id": room_id}
    ).one_or_none()
    if row is None:
        raise Error(404, "ROOM_NOT_FOUND", "Room unavailable.")
    return row.active


def read_seat(connection, seat_id):
    row = (
        connection.execute(text(SEAT_READ + " WHERE s.id=:seat_id"), {"seat_id": seat_id})
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise Error(404, "SEAT_NOT_FOUND", "Seat unavailable.")
    return dict(row)


def list_room_seats(connection, room_id, limit, offset):
    room_exists(connection, room_id)
    rows = connection.execute(
        text(SEAT_READ + " WHERE s.room_id=:room_id ORDER BY s.id LIMIT :limit OFFSET :offset"),
        {"room_id": room_id, "limit": limit, "offset": offset},
    ).mappings()
    return {"items": [dict(row) for row in rows], "limit": limit, "offset": offset}


def register_catalogue_routes(app, database, authenticate, service_scope, csrf_guard, audit):
    def inventory_reader(user=Depends(authenticate)):
        require_permission(user, "catalogue.manage")
        return user

    def manager(request: Request, user=Depends(inventory_reader)):
        csrf_guard(request)
        return user

    @app.get("/api/v1/seats/{seat_id}", response_model=Seat, responses=CATALOGUE_ERRORS)
    def seat_reference(seat_id: str, user=Depends(authenticate), connection=Depends(database)):
        require_permission(user, "catalogue.room.read")
        return read_seat(connection, seat_id)

    @app.get("/api/v1/internal/seats/{seat_id}", response_model=Seat, responses=CATALOGUE_ERRORS)
    def service_seat_reference(
        seat_id: str, source=service_scope("catalogue.seat.read"), connection=Depends(database)
    ):
        return read_seat(connection, seat_id)

    @app.get("/api/v1/internal/rooms/{room_id}", response_model=Room, responses=CATALOGUE_ERRORS)
    def service_room_reference(
        room_id: str, source=service_scope("catalogue.room.read"), connection=Depends(database)
    ):
        return read_room(connection, room_id)

    @app.get(
        "/api/v1/internal/rooms/{room_id}/seats",
        response_model=SeatList,
        responses=CATALOGUE_ERRORS,
    )
    def service_room_seats(
        room_id: str,
        limit: Annotated[int, Query(ge=1, le=100)] = 20,
        offset: Annotated[int, Query(ge=0, le=100000)] = 0,
        source=service_scope("catalogue.seat.read"),
        connection=Depends(database),
    ):
        return list_room_seats(connection, room_id, limit, offset)

    @app.get("/api/v1/admin/rooms", response_model=RoomList, responses=CATALOGUE_ERRORS)
    def rooms_inventory(
        limit: Annotated[int, Query(ge=1, le=100)] = 20,
        offset: Annotated[int, Query(ge=0, le=100000)] = 0,
        user=Depends(inventory_reader),
        connection=Depends(database),
    ):
        rows = (
            connection.execute(
                text(f"""SELECT {ROOM_COLUMNS} FROM d.rooms
                    ORDER BY building, number, id LIMIT :limit OFFSET :offset"""),
                {"limit": limit, "offset": offset},
            )
            .mappings()
            .all()
        )
        total = connection.execute(text("SELECT count(*) FROM d.rooms")).scalar_one()
        return {
            "items": [{**row, "time_zone": "Asia/Shanghai"} for row in rows],
            "total": total,
            "limit": limit,
            "offset": offset,
        }

    @app.get(
        "/api/v1/admin/rooms/{room_id}/seats", response_model=SeatList, responses=CATALOGUE_ERRORS
    )
    def room_seats_inventory(
        room_id: str,
        limit: Annotated[int, Query(ge=1, le=100)] = 20,
        offset: Annotated[int, Query(ge=0, le=100000)] = 0,
        user=Depends(inventory_reader),
        connection=Depends(database),
    ):
        return list_room_seats(connection, room_id, limit, offset)

    @app.post(
        "/api/v1/admin/rooms", status_code=201, response_model=Room, responses=CATALOGUE_ERRORS
    )
    def register_room(data: RoomRegistration, user=Depends(manager), connection=Depends(database)):
        row = (
            connection.execute(
                text(f"""INSERT INTO d.rooms
                    (id, building, number, name, ownership, department_id, opening_hours,
                     booking_modes, active)
                    SELECT :id, :building, :number, :name, :ownership, :department_id,
                        CAST(:hours AS jsonb), CAST(:modes AS jsonb), false
                    WHERE CAST(:department_id AS text) IS NULL OR
                        EXISTS (SELECT 1 FROM d.departments WHERE id=:department_id)
                    ON CONFLICT (building, number) DO NOTHING
                    RETURNING {ROOM_COLUMNS}"""),
                {
                    **data.model_dump(exclude={"opening_hours", "booking_modes"}),
                    "id": uuid4().hex,
                    "hours": data.serialized_hours(),
                    "modes": json.dumps(sorted(data.booking_modes)),
                },
            )
            .mappings()
            .one_or_none()
        )
        if row is None:
            if (
                data.department_id
                and not connection.execute(
                    text("SELECT id FROM d.departments WHERE id=:department_id"),
                    {"department_id": data.department_id},
                ).first()
            ):
                raise Error(404, "DEPARTMENT_NOT_FOUND", "Department unavailable.")
            raise Error(
                409, "ROOM_LABEL_CONFLICT", "That building already has a room with that number."
            )
        audit(connection, user["id"], "catalogue.room.register", "success")
        connection.commit()
        return {**row, "time_zone": "Asia/Shanghai"}

    @app.patch("/api/v1/admin/rooms/{room_id}", response_model=Room, responses=CATALOGUE_ERRORS)
    def rename_room(
        room_id: str, data: RoomLabel, user=Depends(manager), connection=Depends(database)
    ):
        try:
            row = (
                connection.execute(
                    text(f"""UPDATE d.rooms SET building=:building, number=:number, name=:name
                        WHERE id=:room_id RETURNING {ROOM_COLUMNS}"""),
                    {"room_id": room_id, **data.model_dump()},
                )
                .mappings()
                .one_or_none()
            )
        except IntegrityError as exc:
            if getattr(exc.orig, "sqlstate", None) != "23505":
                raise
            raise Error(
                409, "ROOM_LABEL_CONFLICT", "That building already has a room with that number."
            ) from exc
        if row is None:
            raise Error(404, "ROOM_NOT_FOUND", "Room unavailable.")
        audit(connection, user["id"], "catalogue.room.rename", "success")
        connection.commit()
        return {**row, "time_zone": "Asia/Shanghai"}

    @app.put(
        "/api/v1/admin/rooms/{room_id}/opening-hours",
        response_model=Room,
        responses=CATALOGUE_ERRORS,
    )
    def update_hours(
        room_id: str, data: RoomHours, user=Depends(manager), connection=Depends(database)
    ):
        row = (
            connection.execute(
                text(f"""UPDATE d.rooms SET opening_hours=CAST(:hours AS jsonb)
                    WHERE id=:room_id AND NOT active RETURNING {ROOM_COLUMNS}"""),
                {"room_id": room_id, "hours": data.serialized_hours()},
            )
            .mappings()
            .one_or_none()
        )
        if row is None:
            room_exists(connection, room_id)
            raise Error(409, "ROOM_ACTIVE", "Live room hours require a coordinated update.")
        audit(connection, user["id"], "catalogue.room.hours.update", "success")
        connection.commit()
        return {**row, "time_zone": "Asia/Shanghai"}

    @app.put(
        "/api/v1/admin/rooms/{room_id}/active", response_model=Room, responses=CATALOGUE_ERRORS
    )
    def set_room_active(
        room_id: str, data: ActiveStatus, user=Depends(manager), connection=Depends(database)
    ):
        changed = connection.execute(
            text("""UPDATE d.rooms SET active=:active
                    WHERE id=:room_id AND active<>:active RETURNING id"""),
            {"room_id": room_id, "active": data.active},
        ).first()
        room = read_room(connection, room_id)
        if changed:
            action = "catalogue.room.activate" if data.active else "catalogue.room.deactivate"
            audit(connection, user["id"], action, "success")
        connection.commit()
        return room

    @app.post(
        "/api/v1/admin/rooms/{room_id}/seats",
        status_code=201,
        response_model=Seat,
        responses=CATALOGUE_ERRORS,
    )
    def register_seat(
        room_id: str, data: SeatRegistration, user=Depends(manager), connection=Depends(database)
    ):
        room_active = room_exists(connection, room_id)
        row = (
            connection.execute(
                text("""INSERT INTO d.seats (id, room_id, number, outlet_type)
                    VALUES (:id, :room_id, :number, :outlet_type)
                    ON CONFLICT (room_id, number) DO NOTHING
                    RETURNING id, room_id, number, outlet_type, active"""),
                {"id": uuid4().hex, "room_id": room_id, **data.model_dump()},
            )
            .mappings()
            .one_or_none()
        )
        if row is None:
            raise Error(
                409, "SEAT_LABEL_CONFLICT", "That room already has a seat with that number."
            )
        audit(connection, user["id"], "catalogue.seat.register", "success")
        connection.commit()
        return {**row, "room_active": room_active}

    @app.patch("/api/v1/admin/seats/{seat_id}", response_model=Seat, responses=CATALOGUE_ERRORS)
    def update_seat(
        seat_id: str, data: SeatRegistration, user=Depends(manager), connection=Depends(database)
    ):
        try:
            connection.execute(
                text(
                    "UPDATE d.seats SET number=:number, outlet_type=:outlet_type WHERE id=:seat_id"
                ),
                {"seat_id": seat_id, **data.model_dump()},
            )
        except IntegrityError as exc:
            if getattr(exc.orig, "sqlstate", None) != "23505":
                raise
            raise Error(
                409, "SEAT_LABEL_CONFLICT", "That room already has a seat with that number."
            ) from exc
        result = read_seat(connection, seat_id)
        audit(connection, user["id"], "catalogue.seat.update", "success")
        connection.commit()
        return result

    @app.put(
        "/api/v1/admin/seats/{seat_id}/active", response_model=Seat, responses=CATALOGUE_ERRORS
    )
    def set_seat_active(
        seat_id: str, data: ActiveStatus, user=Depends(manager), connection=Depends(database)
    ):
        changed = connection.execute(
            text("""UPDATE d.seats SET active=:active
                    WHERE id=:seat_id AND active<>:active RETURNING id"""),
            {"seat_id": seat_id, "active": data.active},
        ).first()
        seat = read_seat(connection, seat_id)
        if changed:
            action = "catalogue.seat.activate" if data.active else "catalogue.seat.deactivate"
            audit(connection, user["id"], action, "success")
        connection.commit()
        return seat
