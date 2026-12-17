from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StringConstraints, model_validator


DocumentId = Annotated[str, StringConstraints(min_length=1, max_length=128)]


class BenefitState(BaseModel):
    benefit_id: str
    saved: bool = False
    planned: bool = False
    document_checks: dict[str, bool] = Field(default_factory=dict)


class BenefitStateList(BaseModel):
    items: list[BenefitState]


class BenefitStatePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    saved: StrictBool | None = None
    planned: StrictBool | None = None
    document_checks: Annotated[dict[DocumentId, StrictBool], Field(max_length=100)] = Field(default_factory=dict)

    @model_validator(mode="after")
    def flags_cannot_be_null(self):
        for flag in ("saved", "planned"):
            if flag in self.model_fields_set and getattr(self, flag) is None:
                raise ValueError(f"{flag} must be true or false")
        return self

    @property
    def enables_any_state(self) -> bool:
        return self.saved is True or self.planned is True or any(self.document_checks.values())
