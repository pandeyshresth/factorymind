from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: "UserOut"


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    email: str
    role: str


class UserCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: str = Field(min_length=3, max_length=200)
    password: str = Field(min_length=8, max_length=200)
    role: str = Field(pattern="^(technician|supervisor|admin)$")


class MachineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    type: str
    location: str


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    filename: str
    machine_type: str
    status: str
    error: str | None
    created_at: datetime


class ChatIn(BaseModel):
    question: str = Field(min_length=2, max_length=2000)
    machine_id: int | None = None


class IncidentIn(BaseModel):
    machine_id: int
    description: str = Field(min_length=3, max_length=4000)
    fault_code: str = Field(default="UNKNOWN", max_length=40)


class IncidentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    machine_id: int
    fault_code: str
    description: str
    source: str
    started_at: datetime
    resolved_at: datetime | None
    resolution: str | None


class ResolveIn(BaseModel):
    resolution: str = Field(min_length=3, max_length=4000)


class DraftIn(BaseModel):
    incident_id: int


class ReviewIn(BaseModel):
    note: str | None = Field(default=None, max_length=2000)


class StatusIn(BaseModel):
    status: str = Field(pattern="^(in_progress|done)$")
    resolution: str | None = Field(default=None, max_length=4000)


class WorkOrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    incident_id: int
    draft: dict
    status: str
    created_by: int | None
    approved_by: int | None
    review_note: str | None
    created_at: datetime
    updated_at: datetime


class SensorIn(BaseModel):
    machine_id: int
    ts: datetime | None = None
    product_type: str = Field(default="M", pattern="^[LMH]$")
    air_temp: float = Field(ge=250, le=400)
    process_temp: float = Field(ge=250, le=420)
    rpm: float = Field(ge=0, le=10000)
    torque: float = Field(ge=0, le=200)
    tool_wear: float = Field(ge=0, le=1000)


class SensorBatch(BaseModel):
    readings: list[SensorIn] = Field(min_length=1, max_length=500)


class AskIn(BaseModel):
    question: str = Field(min_length=3, max_length=500)


Token.model_rebuild()
