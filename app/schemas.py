from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from .config import STATUSES


class TaskCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    engineer: str
    hostname: str = ""
    client_name: str
    contact_number: str = ""
    location: str = ""
    last_logged_on: str = ""
    os_name: str = ""
    serial_number: str = ""
    hw_model: str = ""
    appointment_date: str
    remark: str = ""
    status: str = "Pending"

    @field_validator("status")
    @classmethod
    def valid_status(cls, value: str) -> str:
        if value not in STATUSES:
            raise ValueError("Invalid status")
        return value

    @model_validator(mode="after")
    def has_identifier(self):
        if not self.hostname and not self.serial_number and not (self.client_name and any(ch.isdigit() for ch in self.contact_number)):
            raise ValueError("Provide Hostname, Serial-Number, or both Name and Contact number")
        return self


class TaskUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    status: Optional[str] = None
    remark: Optional[str] = None
    appointment_date: Optional[str] = None
    checklist: Optional[dict[str, bool]] = None

    @field_validator("status")
    @classmethod
    def valid_status(cls, value: str | None) -> str | None:
        if value is not None and value not in STATUSES:
            raise ValueError("Invalid status")
        return value


class SupervisorUnlock(BaseModel):
    pin: str


class StaffLogin(BaseModel):
    staff_id: str
    password: str


class StaffCredentials(BaseModel):
    staff_id: str
    password: str


class SupervisorPinChange(BaseModel):
    current_pin: str
    new_pin: str
