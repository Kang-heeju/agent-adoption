from typing import Self

from pydantic import BaseModel, ConfigDict

SCHEMA_VERSION = "0.3.0"


class FrozenModel(BaseModel):
    """Immutable model that rejects unknown fields, so contract drift fails loudly."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    def updated(self, **changes: object) -> Self:
        """Validated copy with some fields replaced (`model_copy` skips validation)."""
        return type(self).model_validate({**self.model_dump(), **changes})
