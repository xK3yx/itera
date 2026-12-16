from pydantic import BaseModel, ConfigDict, Field


class PathwayRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    text: str = Field(min_length=2, max_length=200)
    background: str | None = Field(default=None, max_length=500)
    hours_per_week: int | None = Field(default=None, ge=1, le=60)
    weeks: int | None = Field(default=None, ge=1, le=104)
    goal: str | None = Field(default=None, max_length=200)


class ClaimRequest(BaseModel):
    ids: list[str] = Field(max_length=50)
