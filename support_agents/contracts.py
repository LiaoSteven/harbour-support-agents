from typing import Literal

from pydantic import BaseModel, Field


Topic = Literal["refund", "shipping"]


class OrderEvidence(BaseModel):
    order_id: str = Field(pattern=r"^HBR-\d{4}$")
    status: Literal["Dispatched", "Processing", "Delivered"]
    update: str = Field(min_length=1, max_length=300)


class PolicyEvidence(BaseModel):
    topic: Topic
    reference: str = Field(min_length=1, max_length=30)
    rule: str = Field(min_length=1, max_length=350)


class OrderResult(BaseModel):
    order: OrderEvidence | None
