from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class RecallRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    text: str = Field(min_length=1, max_length=4000)
    built: str | None = Field(default=None, max_length=1000)
    mark: Literal["got", "partly", "missed"]


class ReviewSwitch(BaseModel):
    review_enabled: bool


class Checks(BaseModel):
    done: list[int] = Field(max_length=200)  # problem-set indexes


class CheckImport(BaseModel):
    steps: dict[str, list[int]]  # step id -> problem-set indexes
