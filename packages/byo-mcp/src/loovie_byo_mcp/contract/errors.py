"""Errors raised while talking to a Loovie BYO server."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .models import TaskStatus

# Actionable hints for the failure codes operators actually hit. Unknown codes
# fall through to the server's own message.
_FAIL_CODE_HINTS: Mapping[str, str] = {
    "MODEL_NOT_ENABLED": (
        "That model is not enabled on this BYO server. Check config.yaml on the "
        "server, or pick one of the models listed by loovie_capabilities."
    ),
    "MODEL_FILES_MISSING": (
        "The server is missing model files for this workflow. Download them on "
        "the BYO server (see docs/25-huggingface-and-gated-models.md) and retry."
    ),
    "WORKFLOW_NOT_FOUND": (
        "The requested workflow or variant is not installed on this server. "
        "Refresh capabilities and pick an advertised model/variant."
    ),
    "WORKFLOW_REJECTED": (
        "The inference backend refused the prompt before queueing it. Check the "
        "prompt and generation settings, then retry."
    ),
    "SUBMISSION_ERROR": (
        "The server could not enqueue the job with its inference backend. Retry "
        "in a moment; if it persists, check the server logs."
    ),
    "EXECUTION_ERROR": (
        "A workflow node failed during execution. The server's failMsg usually "
        "names the cause (missing model, CUDA OOM, ...)."
    ),
    "OUTPUT_MISSING": (
        "The workflow ran but produced no output file. This is a server-side "
        "workflow bug; check the save node on the BYO server."
    ),
    "HISTORY_MISSING": (
        "The task disappeared from the backend's history (often a server "
        "restart mid-run). It is safe to retry."
    ),
    "TIMEOUT": "The server's internal timeout fired before the job completed.",
    "CONTENT_POLICY_VIOLATION": (
        "The prompt was refused by a content safety check. Revise it and retry."
    ),
    "CONTENT_POLICY_VIOLATION_NSFW_DETECTED": (
        "Adult/sexual content was detected. Revise the prompt."
    ),
    "CONTENT_POLICY_VIOLATION_MINOR_DETECTED": (
        "Depiction of minors was detected. This is not allowed."
    ),
    "CONTENT_POLICY_VIOLATION_VIOLENCE_DETECTED": (
        "Graphic violence/gore was detected. Revise the prompt."
    ),
    "CONTENT_POLICY_VIOLATION_COPYRIGHT_DETECTED": (
        "Protected IP or likeness was detected. Revise the prompt."
    ),
    "CONTENT_MODERATION_ERROR": (
        "The safety check itself errored. Retry, or check the server's moderation model."
    ),
    "BODY_NOT_DETECTED": (
        "The workflow could not locate a person in the input. Pick a different reference frame."
    ),
    "INSUFFICIENT_MOTION": "The input has no animatable subject. Pick a different first frame.",
    "GENERATION_FAILED": "Generation failed for an unclassified reason. Check the server logs.",
    "MODE_UNSUPPORTED": (
        "That mode is not advertised by the selected model. Refresh capabilities and retry."
    ),
    "VARIANT_UNSUPPORTED": "That variant does not belong to the selected model.",
    "RESOLUTION_UNSUPPORTED": "That resolution is not advertised by the selected model.",
    "ASPECT_RATIO_UNSUPPORTED": "That aspect ratio is not advertised by the selected model.",
    "DURATION_UNSUPPORTED": "That duration is not advertised by the selected model.",
    "REFERENCES_UNSUPPORTED": "The reference inputs are not valid for the selected model/mode.",
    "REFERENCES_REQUIRED": "This mode requires reference inputs.",
    "AUDIO_UNSUPPORTED": "The selected model does not support this audio option.",
    "REFERENCE_AUDIO_UNSUPPORTED": "Reference audio is not supported for this model/mode/count.",
    "REFERENCE_VIDEO_UNSUPPORTED": "Reference video is not supported for this model/mode/count.",
    "REFERENCE_VIDEO_REQUIRED": "This mode requires exactly one reference video.",
    "START_FRAME_REQUIRED": "This mode requires start_frame_url.",
    "END_FRAME_REQUIRED": "fl2v requires end_frame_url (and start_frame_url).",
    "SOURCE_VIDEO_REQUIRED": "This mode requires source_video_url.",
    "SOURCE_VIDEO_UNSUPPORTED": "source_video_url is only valid for edit/retake/extend/upscale.",
    "RETAKE_RANGE_INVALID": "The retake window is missing or outside the model's limits.",
    "EXTEND_SIDE_INVALID": "extend_side must be 'start' or 'end'.",
    "CONTEXT_UNSUPPORTED": "context_seconds is not valid here or exceeds the model's limit.",
    "CAMERA_MOTION_UNSUPPORTED": "The selected model does not advertise that camera motion.",
    "KEEP_ORIGINAL_AUDIO_UNSUPPORTED": "keep_original_audio is not supported for this model/mode.",
    "COVER_UNSUPPORTED": "The selected model does not advertise song-cover support.",
    "COVER_AUDIO_REQUIRED": "audio_url must be a valid public http(s) URL.",
    "COVER_AUDIO_TOO_LONG": "audio_url is longer than the server accepts.",
    "COVER_SOURCE_CONFLICT": "Send either audio_url or score for a cover, not both.",
    "STORY_ERROR": "A story clip or the final movie failed. Check failMsg and the BYO server logs.",
}


def hint_for(fail_code: str | None) -> str | None:
    if not fail_code:
        return None
    return _FAIL_CODE_HINTS.get(fail_code)


class ContractError(Exception):
    """The BYO server returned an error envelope or was unreachable."""

    def __init__(
        self,
        message: str,
        *,
        code: int | None = None,
        fail_code: str | None = None,
        payload: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.fail_code = fail_code
        self.payload = payload or {}

    @property
    def hint(self) -> str | None:
        return hint_for(self.fail_code)


class TaskFailedError(Exception):
    """A generation task reached ``state: failed``."""

    def __init__(self, status: TaskStatus) -> None:
        super().__init__(status.fail_msg or status.fail_code or "Generation failed")
        self.status = status

    @property
    def hint(self) -> str | None:
        return hint_for(self.status.fail_code)


class JobTimeoutError(Exception):
    """The client-side wait timed out; the task keeps running server-side."""

    def __init__(self, task_id: str, kind: str, status: TaskStatus | None) -> None:
        super().__init__(f"Task {task_id} is still running after the wait timeout.")
        self.task_id = task_id
        self.kind = kind
        self.status = status
