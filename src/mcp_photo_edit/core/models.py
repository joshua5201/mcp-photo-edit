"""Renderer-neutral public contracts for RAW editing workflows."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, JsonValue, field_validator, model_validator

SchemaVersion = Literal["1.0"]
OrientationDegrees = Literal[-90, 0, 90, 180]
RGBRow = tuple[float, float, float]


class ContractModel(BaseModel):
    """Strict base for every public contract model."""

    model_config = ConfigDict(extra="forbid", validate_assignment=True)


class CropRect(ContractModel):
    """Normalized crop rectangle in developed-image coordinates."""

    left: float = Field(ge=0.0, le=1.0)
    top: float = Field(ge=0.0, le=1.0)
    right: float = Field(ge=0.0, le=1.0)
    bottom: float = Field(ge=0.0, le=1.0)

    @model_validator(mode="after")
    def validate_positive_area(self) -> Self:
        """Reject zero-size or inverted rectangles."""

        if self.left >= self.right:
            raise ValueError("crop.left must be less than crop.right")
        if self.top >= self.bottom:
            raise ValueError("crop.top must be less than crop.bottom")
        return self


class GeometryState(ContractModel):
    """Renderer-neutral geometry applied before crop coordinates are interpreted."""

    orientation: OrientationDegrees = 0
    crop: CropRect | None = None


class RGBMixer(ContractModel):
    """Per-output RGB mixer rows in percentage units."""

    red: RGBRow = (100.0, 0.0, 0.0)
    green: RGBRow = (0.0, 100.0, 0.0)
    blue: RGBRow = (0.0, 0.0, 100.0)

    @field_validator("red", "green", "blue")
    @classmethod
    def validate_row(cls, value: RGBRow) -> RGBRow:
        """Require three bounded channel weights per row."""

        if len(value) != 3:
            raise ValueError("rgb_mixer rows must contain exactly three values")
        if any(channel < -500.0 or channel > 500.0 for channel in value):
            raise ValueError("rgb_mixer values must be between -500 and 500")
        return value

    def is_identity(self) -> bool:
        """Return whether the mixer uses the default channel routing."""

        return self == RGBMixer()


class AdjustmentState(ContractModel):
    """Complete renderer-neutral adjustment snapshot."""

    exposure: float = Field(default=0.0, ge=-5.0, le=5.0)
    contrast: float = Field(default=0.0, ge=-100.0, le=100.0)
    saturation: float = Field(default=0.0, ge=-100.0, le=100.0)
    rgb_mixer: RGBMixer | None = None
    denoise_luma: float = Field(default=0.0, ge=0.0, le=100.0)
    denoise_detail: float = Field(default=0.0, ge=0.0, le=100.0)
    denoise_chroma: float = Field(default=0.0, ge=0.0, le=100.0)
    color_temperature: float | None = Field(default=None, ge=1500.0, le=60000.0)
    green_balance: float | None = Field(default=None, ge=0.02, le=100.0)
    highlights: float = Field(default=0.0, ge=0.0, le=100.0)
    shadows: float = Field(default=0.0, ge=0.0, le=100.0)
    sharpen_amount: int = Field(default=0, ge=0, le=1000)
    sharpen_radius: float = Field(default=0.5, ge=0.3, le=3.0)
    sharpen_contrast: float = Field(default=20.0, ge=0.0, le=200.0)

    def apply_patch(self, patch: AdjustmentPatch) -> AdjustmentState:
        """Return a snapshot with only explicitly supplied fields updated."""

        data = self.model_dump()
        patch_data = patch.model_dump(exclude_unset=True)
        if (
            "color_temperature" in patch_data
            and "green_balance" not in patch_data
            and data["green_balance"] is None
        ):
            data["green_balance"] = 1.0
        if (
            "green_balance" in patch_data
            and "color_temperature" not in patch_data
            and data["color_temperature"] is None
        ):
            data["color_temperature"] = 6504.0
        data.update(patch_data)
        return AdjustmentState.model_validate(data)

    def reset_fields(self, fields: list[str] | None = None) -> AdjustmentState:
        """Return a snapshot with selected fields restored to defaults."""

        if not fields:
            return AdjustmentState()
        data = self.model_dump()
        defaults = AdjustmentState().model_dump()
        for field_name in fields:
            if field_name not in defaults:
                raise ValueError(f"unknown adjustment field: {field_name}")
            data[field_name] = defaults[field_name]
        return AdjustmentState.model_validate(data)


class AdjustmentPatch(ContractModel):
    """Partial adjustment update; omitted fields remain unchanged."""

    exposure: float | None = Field(default=None, ge=-5.0, le=5.0)
    contrast: float | None = Field(default=None, ge=-100.0, le=100.0)
    saturation: float | None = Field(default=None, ge=-100.0, le=100.0)
    rgb_mixer: RGBMixer | None = None
    denoise_luma: float | None = Field(default=None, ge=0.0, le=100.0)
    denoise_detail: float | None = Field(default=None, ge=0.0, le=100.0)
    denoise_chroma: float | None = Field(default=None, ge=0.0, le=100.0)
    color_temperature: float | None = Field(default=None, ge=1500.0, le=60000.0)
    green_balance: float | None = Field(default=None, ge=0.02, le=100.0)
    highlights: float | None = Field(default=None, ge=0.0, le=100.0)
    shadows: float | None = Field(default=None, ge=0.0, le=100.0)
    sharpen_amount: int | None = Field(default=None, ge=0, le=1000)
    sharpen_radius: float | None = Field(default=None, ge=0.3, le=3.0)
    sharpen_contrast: float | None = Field(default=None, ge=0.0, le=200.0)


class SourceAsset(ContractModel):
    """Stable identity and known geometry for the immutable source asset."""

    asset_id: str = Field(min_length=1)
    content_hash: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    media_type: str = Field(min_length=1)
    pixel_width: int | None = Field(default=None, gt=0)
    pixel_height: int | None = Field(default=None, gt=0)
    exif_orientation: Annotated[int, Field(ge=1, le=8)] | None = None


class DocumentState(ContractModel):
    """Complete durable state for one edited document revision."""

    schema_version: SchemaVersion = "1.0"
    document_id: str = Field(min_length=1)
    source: SourceAsset
    geometry: GeometryState = Field(default_factory=GeometryState)
    adjustments: AdjustmentState = Field(default_factory=AdjustmentState)
    extensions: dict[str, JsonValue] = Field(default_factory=dict)


class AuthorType(StrEnum):
    """Actor responsible for a revision."""

    ORIGINAL = "ORIGINAL"
    HUMAN = "HUMAN"
    AI = "AI"


class RevisionStatus(StrEnum):
    """Lifecycle status for an immutable revision."""

    PENDING = "PENDING"
    READY = "READY"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class Revision(ContractModel):
    """Immutable, durable edit record."""

    schema_version: SchemaVersion = "1.0"
    revision_id: str = Field(min_length=1)
    session_id: str = Field(min_length=1)
    parent_revision_id: str | None = None
    author_type: AuthorType
    state_snapshot: DocumentState
    patch: dict[str, JsonValue] | None = None
    status: RevisionStatus
    created_at: datetime
    engine_compatibility: list[str] = Field(default_factory=list)


class DiagnosticDimensions(ContractModel):
    """Dimensions of the analyzed rendered image."""

    width: int = Field(gt=0)
    height: int = Field(gt=0)


class DiagnosticLumaSummary(ContractModel):
    """Luma distribution measured on an 8-bit rendered image."""

    p01: float = Field(ge=0.0, le=255.0)
    p50: float = Field(ge=0.0, le=255.0)
    p99: float = Field(ge=0.0, le=255.0)
    clipped_black_pct: float = Field(ge=0.0, le=100.0)
    clipped_white_pct: float = Field(ge=0.0, le=100.0)


class DiagnosticRGBBalanceSummary(ContractModel):
    """Mean channel values and advisory color-balance hints."""

    red_mean: float = Field(ge=0.0, le=255.0)
    green_mean: float = Field(ge=0.0, le=255.0)
    blue_mean: float = Field(ge=0.0, le=255.0)
    temperature_hint: str
    tint_hint: str


class DiagnosticSaturationSummary(ContractModel):
    """Saturation distribution in percentage units."""

    p50: float = Field(ge=0.0, le=100.0)
    p95: float = Field(ge=0.0, le=100.0)
    high_saturation_pct: float = Field(ge=0.0, le=100.0)


class DiagnosticSummary(ContractModel):
    """Metrics for the exact rendered revision identified by its parent envelope."""

    analysis_source: Literal["current_rendered_state"] = "current_rendered_state"
    dimensions: DiagnosticDimensions
    luma: DiagnosticLumaSummary
    rgb_balance: DiagnosticRGBBalanceSummary
    saturation: DiagnosticSaturationSummary


class RenderDiagnostics(ContractModel):
    """Revision-bound diagnostics and non-fatal warnings."""

    schema_version: SchemaVersion = "1.0"
    asset_id: str = Field(min_length=1)
    revision_id: str = Field(min_length=1)
    histogram_bins: Literal[256] = 256
    analysis_color_space: Literal["sRGB"] = "sRGB"
    summary: DiagnosticSummary
    warnings: list[str] = Field(default_factory=list)


class RenderKind(StrEnum):
    """Quality class requested from a render engine."""

    PREVIEW = "PREVIEW"
    EXPORT = "EXPORT"


class RenderRequest(ContractModel):
    """Local adapter request passed to a render service."""

    schema_version: SchemaVersion = "1.0"
    command_id: str = Field(min_length=1)
    revision_id: str = Field(min_length=1)
    kind: RenderKind
    source_path: str = Field(min_length=1)
    output_path: str = Field(min_length=1)
    document_state: DocumentState
    preview_max_size: int | None = Field(default=None, ge=64, le=4096)

    @model_validator(mode="after")
    def validate_preview_size(self) -> Self:
        """Allow preview sizing only for preview requests."""

        if self.kind is RenderKind.EXPORT and self.preview_max_size is not None:
            raise ValueError("preview_max_size is only valid for PREVIEW requests")
        return self


class FileArtifact(ContractModel):
    """A file produced by a successful render."""

    path: str = Field(min_length=1)
    media_type: str = Field(min_length=1)
    width: int | None = Field(default=None, gt=0)
    height: int | None = Field(default=None, gt=0)
    content_hash: str | None = Field(default=None, pattern=r"^sha256:[0-9a-f]{64}$")


class RendererInfo(ContractModel):
    """Engine identity reported with a render result."""

    name: str = Field(min_length=1)
    version: str | None = None
    adapter_version: str = Field(min_length=1)


class RenderResult(ContractModel):
    """Successful render response bound to command, asset, and revision."""

    schema_version: SchemaVersion = "1.0"
    command_id: str = Field(min_length=1)
    asset_id: str = Field(min_length=1)
    revision_id: str = Field(min_length=1)
    kind: RenderKind
    artifact: FileArtifact
    renderer: RendererInfo
    diagnostics: RenderDiagnostics | None = None
    warnings: list[str] = Field(default_factory=list)


class ErrorCode(StrEnum):
    """Stable error categories shared by all transports."""

    VALIDATION_ERROR = "VALIDATION_ERROR"
    NOT_FOUND = "NOT_FOUND"
    CONFLICT = "CONFLICT"
    UNSUPPORTED_OPERATION = "UNSUPPORTED_OPERATION"
    ASSET_UNAVAILABLE = "ASSET_UNAVAILABLE"
    RENDER_FAILED = "RENDER_FAILED"
    CANCELLED = "CANCELLED"
    BACKEND_UNAVAILABLE = "BACKEND_UNAVAILABLE"
    INTERNAL_ERROR = "INTERNAL_ERROR"


class ErrorEnvelope(ContractModel):
    """Transport-independent structured failure."""

    schema_version: SchemaVersion = "1.0"
    code: ErrorCode
    message: str = Field(min_length=1)
    retriable: bool
    command_id: str | None = None
    details: dict[str, JsonValue] = Field(default_factory=dict)


class ServiceResponse(ContractModel):
    """Exactly one successful result or structured error."""

    result: RenderResult | None = None
    error: ErrorEnvelope | None = None

    @model_validator(mode="after")
    def validate_exclusive_payload(self) -> Self:
        """Require precisely one response branch."""

        if (self.result is None) == (self.error is None):
            raise ValueError("exactly one of result or error is required")
        return self


class RenderCapabilities(ContractModel):
    """Discoverable features of a render service implementation."""

    schema_version: SchemaVersion = "1.0"
    renderer: RendererInfo
    render_kinds: list[RenderKind]
    supported_adjustments: list[str]
    output_media_types: list[str]
