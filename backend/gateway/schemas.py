from typing import Any

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    model: str = Field(default="auto", max_length=200)

    messages: list[dict[str, Any]] = Field(
        min_length=1,
        max_length=100,
    )

    stream: bool = False

    max_tokens: int | None = Field(
        default=None,
        ge=1,
        le=4096,
    )

    max_completion_tokens: int | None = Field(
        default=None,
        ge=1,
        le=4096,
    )

    temperature: float | None = Field(
        default=None,
        ge=0,
        le=2,
    )

    top_p: float | None = Field(
        default=None,
        ge=0,
        le=1,
    )

    tools: list[dict[str, Any]] | None = None

    tool_choice: str | dict[str, Any] | None = None

    response_format: dict[str, Any] | None = None

    stream_options: dict[str, Any] | None = None

    stop: str | list[str] | None = None

    def provider_options(self):
        options = self.model_dump(
            exclude_none=True,
            exclude={
                "model",
                "messages",
                "stream",
                "stream_options",
                "max_completion_tokens",
            },
        )

        options["max_tokens"] = (
            self.max_completion_tokens
            or self.max_tokens
            or 512
        )

        return options