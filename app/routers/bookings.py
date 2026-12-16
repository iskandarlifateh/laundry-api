import sqlite3
from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from app.database import get_db, transaction
from app.schemas import BookingIn, BookingOut
from app.security import current_user_id

MAX_UPCOMING = 2
router = APIRouter(prefix="/bookings", tags=["bookings"],
                   dependencies=[Depends(current_user_id)])


def iso(value: datetime) -> str:
    return value.isoformat(timespec="seconds")


def fetch_booking(conn: sqlite3.Connection, booking_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM bookings WHERE id = ?", (booking_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Booking not found")
    return row


def fetch_editable(conn: sqlite3.Connection, booking_id: int, user_id: int) -> sqlite3.Row:
    row = fetch_booking(conn, booking_id)
    if row["user_id"] != user_id:
        raise HTTPException(403, "This booking belongs to another user")
    if row["start_time"] <= iso(datetime.now()):
        raise HTTPException(409, "A started booking cannot be changed")
    return row


def ensure_free(conn: sqlite3.Connection, data: BookingIn, ignore_id: int = 0) -> None:
    # Two intervals overlap if each one starts before the other ends
    clash = conn.execute(
        "SELECT id FROM bookings WHERE machine_number = ? AND id != ? "
        "AND start_time < ? AND end_time > ?",
        (data.machine_number, ignore_id, iso(data.end_time), iso(data.start_time)),
    ).fetchone()
    if clash:
        raise HTTPException(409, "Machine is already booked for that time")


def values(data: BookingIn) -> tuple[str, int, str, str, int, str, bool, str | None]:
    return (data.room_number, data.machine_number, iso(data.start_time),
            iso(data.end_time), data.duration_minutes, data.wash_type,
            data.needs_dryer, data.note)


@router.post("", response_model=BookingOut, status_code=201)
def create_booking(
    data: BookingIn,
    user_id: int = Depends(current_user_id),
    conn: sqlite3.Connection = Depends(get_db),
) -> dict:
    with transaction(conn):
        upcoming = conn.execute(
            "SELECT COUNT(*) FROM bookings WHERE user_id = ? AND end_time > ?",
            (user_id, iso(datetime.now())),
        ).fetchone()[0]
        if upcoming >= MAX_UPCOMING:
            raise HTTPException(409, f"Limit of {MAX_UPCOMING} upcoming bookings reached")
        ensure_free(conn, data)
        cursor = conn.execute(
            "INSERT INTO bookings (user_id, room_number, machine_number, start_time, "
            "end_time, duration_minutes, wash_type, needs_dryer, note) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (user_id, *values(data)),
        )
    return dict(fetch_booking(conn, cursor.lastrowid))


@router.get("", response_model=list[BookingOut])
def list_bookings(
    machine_number: int | None = Query(None, ge=1, le=4),
    day: date | None = None,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    conn: sqlite3.Connection = Depends(get_db),
) -> list[dict]:
    clauses: list[str] = []
    params: list[str | int] = []
    if machine_number is not None:
        clauses.append("machine_number = ?")
        params.append(machine_number)
    if day is not None:
        clauses.append("date(start_time) = ?")
        params.append(day.isoformat())
    # Only fixed strings are joined into SQL; user values go through "?"
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = conn.execute(
        f"SELECT * FROM bookings {where} ORDER BY start_time, id LIMIT ? OFFSET ?",
        (*params, limit, offset),
    ).fetchall()
    return [dict(row) for row in rows]


@router.get("/{booking_id}", response_model=BookingOut)
def get_booking(booking_id: int, conn: sqlite3.Connection = Depends(get_db)) -> dict:
    return dict(fetch_booking(conn, booking_id))


@router.put("/{booking_id}", response_model=BookingOut)
def update_booking(
    booking_id: int,
    data: BookingIn,
    user_id: int = Depends(current_user_id),
    conn: sqlite3.Connection = Depends(get_db),
) -> dict:
    with transaction(conn):
        fetch_editable(conn, booking_id, user_id)
        ensure_free(conn, data, ignore_id=booking_id)
        conn.execute(
            "UPDATE bookings SET room_number = ?, machine_number = ?, start_time = ?, "
            "end_time = ?, duration_minutes = ?, wash_type = ?, needs_dryer = ?, "
            "note = ? WHERE id = ?",
            (*values(data), booking_id),
        )
    return dict(fetch_booking(conn, booking_id))


@router.delete("/{booking_id}", status_code=204)
def delete_booking(
    booking_id: int,
    user_id: int = Depends(current_user_id),
    conn: sqlite3.Connection = Depends(get_db),
) -> Response:
    with transaction(conn):
        fetch_editable(conn, booking_id, user_id)
        conn.execute("DELETE FROM bookings WHERE id = ?", (booking_id,))
    return Response(status_code=204)
