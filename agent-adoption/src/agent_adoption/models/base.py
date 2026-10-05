from pydantic import BaseModel, ConfigDict

SCHEMA_VERSION = "0.1.0"


class FrozenModel(BaseModel):
    """Immutable model that rejects unknown fields, so contract drift fails loudly."""

    model_config = ConfigDict(frozen=True, extra="forbid")
