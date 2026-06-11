from pydantic import BaseModel, Field, field_validator
from datetime import datetime
from app.models.job import JobStatus, LienType


class WebhookPayload(BaseModel):
    homeowner_name: str = Field(..., min_length=2, max_length=200, description="Full legal name of the property owner")
    property_address: str = Field(..., min_length=5, max_length=500, description="Street address of the subject property")
    county: str = Field(..., min_length=2, max_length=100, description="County jurisdiction for the public-record search")
    file_number: str = Field(..., min_length=1, max_length=100, description="Unique file reference number from Applega")
    firm_id: str = Field(..., min_length=1, max_length=100, description="Identifier used to validate the requesting firm")
    matter_id: str = Field(..., min_length=1, max_length=100, description="Matter reference within the firm account")
    account_id: str = Field(..., min_length=1, max_length=100, description="Account identifier for the originating record")

    @field_validator("homeowner_name", "property_address", "county", "file_number", "firm_id", "matter_id", "account_id", mode="before")
    @classmethod
    def strip_whitespace(cls, v):
        if isinstance(v, str):
            return v.strip()
        return v


class WebhookAcknowledgment(BaseModel):
    success: bool = True
    message: str
    data: dict
    timestamp: datetime


class JobStatusResponse(BaseModel):
    success: bool
    data: dict | None = None
    message: str | None = None
