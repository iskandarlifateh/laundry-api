from datetime import datetime, time, timedelta
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

WashType = Literal["cotton", "synthetic", "delicate"]
OPENS, CLOSES = time(7, 0), time(23, 0)
MAX_DAYS_AHEAD = 7


class Credentials(BaseModel):
    username: str = Field(min_length=3, max_length=30, pattern=r"^[a-zA-Z0-9_]+$")
    password: str = Field(min_length=8, max_length=72)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class BookingIn(BaseModel):
    """Data sent by the client. There is deliberately no id or user_id."""

    model_config = ConfigDict(extra="forbid")

    room_number: str = Field(pattern=r"^[1-9]\d{2}$")
    machine_number: int = Field(ge=1, le=4)
    start_time: datetime
    duration_minutes: int = Field(ge=30, le=120, multiple_of=15)
    wash_type: WashType
    needs_dryer: bool = False
    note: str | None = Field(default=None, max_length=200)

    @field_validator("start_time")
    @classmethod
    def check_start(cls, value: datetime) -> datetime:
        if value.tzinfo is not None:
            raise ValueError("send local dormitory time without a timezone")
        value = value.replace(second=0, microsecond=0)
        now = datetime.now()
        if value <= now:
            raise ValueError("start_time must be in the future")
        if value > now + timedelta(days=MAX_DAYS_AHEAD):
            raise ValueError(f"cannot book more than {MAX_DAYS_AHEAD} days ahead")
        return value

    @model_validator(mode="after")
    def check_rules(self) -> Self:
        end = self.end_time
        if (self.start_time.time() < OPENS or end.date() != self.start_time.date()
                or end.time() > CLOSES):
            raise ValueError("laundry room is open 07:00-23:00")
        if self.wash_type == "delicate" and self.needs_dryer:
            raise ValueError("delicate clothes cannot go in the dryer")
        return self

    @property
    def end_time(self) -> datetime:
        return self.start_time + timedelta(minutes=self.duration_minutes)


class BookingOut(BaseModel):
    """Data returned by the API. No future-date check: old rows must load."""

    id: int
    user_id: int
    room_number: str
    machine_number: int
    start_time: datetime
    end_time: datetime
    duration_minutes: int
    wash_type: WashType
    needs_dryer: bool
    note: str | None
