from pydantic import BaseModel, ConfigDict, Field


class GuideMessage(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    message: str = Field(min_length=1, max_length=2000)
    include_notes: bool = False
    step_id: str | None = Field(default=None, max_length=36)  # the step on screen
