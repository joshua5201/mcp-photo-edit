"""Boundary and compatibility tests for public contract models."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from mcp_photo_edit.core import (
    AdjustmentPatch,
    AdjustmentState,
    AuthorType,
    CropRect,
    DocumentState,
    EditBackend,
    ErrorCode,
    ErrorEnvelope,
    GeometryState,
    RenderKind,
    RenderRequest,
    Revision,
    RevisionStatus,
    ServiceResponse,
    SourceAsset,
)


def backend_capabilities(backend: EditBackend) -> object:
    """Exercise the public structural backend boundary during strict type checking."""

    return backend.capabilities()


def source_asset() -> SourceAsset:
    """Return a stable source fixture."""

    return SourceAsset(
        asset_id="asset-1",
        content_hash=f"sha256:{'a' * 64}",
        media_type="image/x-nikon-nef",
        pixel_width=6048,
        pixel_height=4024,
    )


def document_state() -> DocumentState:
    """Return a valid document fixture."""

    return DocumentState(document_id="document-1", source=source_asset())


def test_adjustment_boundaries_and_patch_semantics() -> None:
    state = AdjustmentState().apply_patch(AdjustmentPatch(exposure=5.0, green_balance=1.08))

    assert state.exposure == 5.0
    assert state.green_balance == 1.08
    assert state.color_temperature == 6504.0

    with pytest.raises(ValidationError):
        AdjustmentPatch(exposure=5.01)
    with pytest.raises(ValidationError):
        AdjustmentPatch.model_validate({"sharpen_amount": 0.5})


def test_geometry_rejects_invalid_crop_and_orientation() -> None:
    with pytest.raises(ValidationError):
        CropRect(left=0.8, top=0.1, right=0.2, bottom=0.9)
    with pytest.raises(ValidationError):
        GeometryState.model_validate({"orientation": 45})


def test_document_state_keeps_local_paths_out_of_durable_source() -> None:
    state = document_state()

    assert state.schema_version == "1.0"
    assert "path" not in state.source.model_dump()


def test_render_request_allows_preview_size_only_for_preview() -> None:
    preview = RenderRequest(
        command_id="command-1",
        revision_id="revision-1",
        kind=RenderKind.PREVIEW,
        source_path="C:/photos/source.nef",
        output_path="C:/work/preview.jpg",
        document_state=document_state(),
        preview_max_size=1024,
    )
    assert preview.preview_max_size == 1024

    with pytest.raises(ValidationError):
        RenderRequest(
            command_id="command-2",
            revision_id="revision-1",
            kind=RenderKind.EXPORT,
            source_path="C:/photos/source.nef",
            output_path="C:/work/export.jpg",
            document_state=document_state(),
            preview_max_size=1024,
        )


def test_service_response_requires_exactly_one_branch() -> None:
    failure = ErrorEnvelope(
        code=ErrorCode.RENDER_FAILED,
        message="render failed",
        retriable=False,
        command_id="command-1",
    )
    response = ServiceResponse(error=failure)

    assert response.error is failure
    with pytest.raises(ValidationError):
        ServiceResponse()


def test_revision_uses_complete_versioned_snapshot() -> None:
    revision = Revision(
        revision_id="revision-1",
        session_id="session-1",
        author_type=AuthorType.ORIGINAL,
        state_snapshot=document_state(),
        status=RevisionStatus.READY,
        created_at=datetime.now(UTC),
    )

    assert revision.schema_version == "1.0"
    assert revision.state_snapshot.schema_version == "1.0"
