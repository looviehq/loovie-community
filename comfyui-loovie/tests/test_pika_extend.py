"""Pika Flex extend: model registry, validation, routing, and workflow wiring."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from comfyui_loovie.capabilities import build_capabilities_manifest
from comfyui_loovie.models import (
    available_models,
    find_variant,
    model_descriptor,
    residency_group,
    resolve_workflow,
    validate_request_values,
)
from comfyui_loovie.nodes import NODE_CLASS_MAPPINGS
from comfyui_loovie.nodes.loovie_video_extend import LoovieVideoExtend, LoovieVideoExtendTrim
from comfyui_loovie.server.routes import _inject_inputs, _request_mode

REPO_ROOT = Path(__file__).resolve().parents[2]
WORKFLOW_DIR = REPO_ROOT / "comfyui-loovie" / "workflows"

PIKA_EXTEND_WORKFLOWS = [
    "pika-flex-t2v-official",
    "pika-flex-ref2v-official",
    "pika-flex-extend-official",
    "pika-flex-extend-ref2v-official",
    "pika-flex-extend-turbo",
    "pika-flex-extend-ref2v-turbo",
    "pika-flex-extend-hd",
    "pika-flex-extend-ref2v-hd",
]

PIKA_BASE_WORKFLOWS = [
    "pika-flex-t2v-official",
    "pika-flex-ref2v-official",
]

PIKA_CONFIG = {
    "models": {
        "enabled": {"video": ["pika-flex"], "image": [], "music": [], "sfx": []},
        "defaults": {"video": "pika-flex"},
        "report_hardware": False,
    }
}


def _pika(workflows=None):
    names = workflows or PIKA_EXTEND_WORKFLOWS
    return next(m for m in available_models({}, names) if m.id == "pika-flex")


def _ltx_extend():
    return next(
        m
        for m in available_models({}, ["ltx25-t2v-fast", "ltx25-extend-fast"])
        if m.id == "ltx-2.5"
    )


def test_pika_advertises_extend_and_reference_budget() -> None:
    spec = _pika()
    assert "extend" in spec.capabilities
    assert spec.extend_max_reference_images == 9
    assert spec.max_source_video_seconds == 15
    assert spec.extend_max_duration_seconds == 12
    assert spec.max_context_seconds == 3
    descriptor = model_descriptor(spec, default=False)
    assert descriptor["extendMaxDurationSeconds"] == 12
    assert descriptor["extendMaxReferenceImages"] == 9
    assert descriptor["maxSourceVideoSeconds"] == 15
    assert descriptor["maxContextSeconds"] == 3


@pytest.mark.parametrize("variant", ["official", "turbo", "hd"])
def test_pika_extend_selects_the_reference_graph_only_when_needed(variant: str) -> None:
    models = available_models({}, PIKA_EXTEND_WORKFLOWS)
    _spec, _variant, workflow = resolve_workflow(
        models,
        model_id="pika-flex",
        mode="extend",
        variant_id=variant,
        default_model_id="pika-flex",
    )
    assert workflow == f"pika-flex-extend-{variant}"

    spec, _variant, workflow = resolve_workflow(
        models,
        model_id="pika-flex",
        mode="extend",
        variant_id=variant,
        default_model_id="pika-flex",
        has_reference_images=True,
    )
    assert workflow == f"pika-flex-extend-ref2v-{variant}"
    assert residency_group(spec, "extend") == "h3-fl2va"
    assert residency_group(spec, "extend", has_reference_images=True) == "h3-ref2va"


def test_pika_without_extend_workflows_does_not_advertise_extend() -> None:
    spec = _pika(PIKA_BASE_WORKFLOWS)
    assert "extend" not in spec.capabilities
    assert spec.extend_max_reference_images == 0
    descriptor = model_descriptor(spec, default=False)
    assert "extendMaxReferenceImages" not in descriptor
    assert "extendMaxDurationSeconds" not in descriptor


def test_pika_extension_validation_and_reference_rules() -> None:
    spec = _pika()
    official = find_variant(spec, "official")
    assert (
        validate_request_values(
            spec,
            official,
            mode="extend",
            has_source_video=True,
            reference_count=9,
            extend_side="end",
            context_seconds=3,
            duration=12,
        )
        is None
    )
    assert (
        validate_request_values(
            spec,
            official,
            mode="extend",
            has_source_video=True,
            reference_count=10,
            extend_side="end",
            duration=5,
        )
        == "REFERENCES_UNSUPPORTED"
    )
    assert (
        validate_request_values(
            spec,
            official,
            mode="extend",
            has_source_video=True,
            reference_count=1,
            has_start_frame=True,
            extend_side="end",
            duration=5,
        )
        == "REFERENCES_UNSUPPORTED"
    )
    assert (
        validate_request_values(
            spec,
            official,
            mode="extend",
            has_source_video=True,
            context_seconds=4,
            extend_side="end",
            duration=5,
        )
        == "CONTEXT_UNSUPPORTED"
    )
    assert (
        validate_request_values(
            spec,
            official,
            mode="extend",
            has_source_video=True,
            extend_side="end",
            duration=13,
        )
        == "DURATION_UNSUPPORTED"
    )

    ltx = _ltx_extend()
    ltx_variant = find_variant(ltx, "fast")
    assert (
        validate_request_values(
            ltx,
            ltx_variant,
            mode="extend",
            has_source_video=True,
            reference_count=1,
            extend_side="end",
            duration=5,
        )
        == "REFERENCES_UNSUPPORTED"
    )


def test_request_mode_infers_extend_with_references() -> None:
    assert (
        _request_mode(
            {
                "source_video_url": "https://example.com/source.mp4",
                "extend_side": "end",
                "reference_image_urls": ["https://example.com/ref.png"],
            },
            "video",
        )
        == "extend"
    )


def test_injection_populates_the_h3_extend_node_and_reference_slots() -> None:
    workflow = json.loads((WORKFLOW_DIR / "pika-flex-extend-ref2v-official.json").read_text())
    _inject_inputs(
        workflow,
        {
            "mode": "extend",
            "prompt": "<Picture 1> steps into the snowy street",
            "source_video_url": "https://example.com/source.mp4",
            "reference_image_urls": ["https://example.com/ref.png"],
            "extend_side": "start",
            "context_seconds": 1.5,
            "duration": 5,
            "aspect_ratio": "16:9",
            "resolution": "540p",
            "seed": 42,
            "_loovie_max_source_video_seconds": 15,
        },
    )
    extend = workflow["60"]["inputs"]
    assert extend["video_url"] == "https://example.com/source.mp4"
    assert extend["duration_seconds"] == 5.0
    assert extend["context_seconds"] == 1.5
    assert extend["extend_side"] == "start"
    # The node reads the source's own rate and window; nothing to inject.
    assert "max_frames" not in extend
    assert "fps" not in extend
    assert workflow["12"]["inputs"]["image_url_1"] == "https://example.com/ref.png"
    assert workflow["40"]["inputs"]["length"] == ["60", 2]
    assert workflow["43"]["inputs"]["conditioning"] == ["61", 0]
    assert workflow["61"]["inputs"]["image"] == ["60", 0]
    assert workflow["61"]["inputs"]["audio"] == ["60", 1]
    assert workflow["61"]["inputs"]["frame_idx"] == ["60", 3]


def test_injection_keeps_the_graph_defaults_for_omitted_values() -> None:
    workflow = json.loads((WORKFLOW_DIR / "pika-flex-extend-official.json").read_text())
    _inject_inputs(
        workflow,
        {"mode": "extend", "prompt": "x", "source_video_url": "https://example.com/source.mp4"},
    )
    extend = workflow["60"]["inputs"]
    assert extend["duration_seconds"] == 5.0
    assert extend["context_seconds"] == 1.0
    assert extend["extend_side"] == "end"


def test_extend_node_outputs_match_the_graph_links() -> None:
    assert LoovieVideoExtend.RETURN_NAMES[2:] == (
        "TOTAL_FRAMES",
        "GUIDE_FRAME_INDEX",
        "KEEP_START",
        "KEEP_FRAMES",
    )
    assert len(LoovieVideoExtend.RETURN_TYPES) == len(LoovieVideoExtend.RETURN_NAMES)
    assert NODE_CLASS_MAPPINGS["LoovieVideoExtendTrim"] is LoovieVideoExtendTrim


@pytest.mark.parametrize(
    "name,conditioner",
    [
        ("pika-flex-extend-official.json", "MiniMaxH3ImageToVideo"),
        ("pika-flex-extend-turbo.json", "MiniMaxH3ImageToVideo"),
        ("pika-flex-extend-hd.json", "MiniMaxH3ImageToVideo"),
        ("pika-flex-extend-ref2v-official.json", "LoovieH3ReferenceToVideo"),
        ("pika-flex-extend-ref2v-turbo.json", "LoovieH3ReferenceToVideo"),
        ("pika-flex-extend-ref2v-hd.json", "LoovieH3ReferenceToVideo"),
    ],
)
def test_pika_extend_workflows_have_required_nodes_and_links(name: str, conditioner: str) -> None:
    workflow = json.loads((WORKFLOW_DIR / name).read_text())
    classes = {node["class_type"] for node in workflow.values()}
    assert {"LoovieVideoExtend", "MiniMaxH3AddGuide", conditioner, "SaveVideo"} <= classes
    # The saved file must go through the trim, or it replays the context.
    assert workflow["62"]["class_type"] == "LoovieVideoExtendTrim"
    assert workflow["62"]["inputs"] == {
        "images": ["46", 0],
        "audio": ["47", 0],
        "keep_start": ["60", 4],
        "keep_frames": ["60", 5],
    }
    assert workflow["48"]["inputs"]["images"] == ["62", 0]
    assert workflow["48"]["inputs"]["audio"] == ["62", 1]
    for node_id, node in workflow.items():
        for input_name, value in node.get("inputs", {}).items():
            if isinstance(value, list) and len(value) == 2 and isinstance(value[0], str):
                assert value[0] in workflow, f"{name}:{node_id}.{input_name} -> {value[0]}"


def test_config_registers_the_pika_extend_workflows() -> None:
    config = yaml.safe_load((REPO_ROOT / "comfyui-loovie" / "config.yaml").read_text())
    registered = config["workflows"]
    for name in (
        "pika-flex-extend-official",
        "pika-flex-extend-turbo",
        "pika-flex-extend-hd",
        "pika-flex-extend-ref2v-official",
        "pika-flex-extend-ref2v-turbo",
        "pika-flex-extend-ref2v-hd",
    ):
        assert name in registered
        assert (REPO_ROOT / "comfyui-loovie" / registered[name]["file"]).exists()


def test_capabilities_expose_and_downgrade_extend_references() -> None:
    manifest = build_capabilities_manifest(
        PIKA_EXTEND_WORKFLOWS, "test", config=PIKA_CONFIG, contract_version=3
    )
    flex = manifest["models"]["ss_videos"][0]
    assert "extend" in flex["capabilities"]
    assert flex["extendMaxReferenceImages"] == 9

    v2 = build_capabilities_manifest(
        PIKA_EXTEND_WORKFLOWS, "test", config=PIKA_CONFIG, contract_version=2
    )
    legacy = v2["models"]["ss_videos"][0]
    assert "extend" not in legacy["capabilities"]
    assert "extendMaxReferenceImages" not in legacy
