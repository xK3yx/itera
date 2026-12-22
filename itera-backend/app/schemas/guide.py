from pydantic import BaseModel, ConfigDict, Field


class GuideMessage(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    message: str = Field(min_length=1, max_length=2000)
    include_notes: bool = False
