"""Pruna image accelerations: P-Image-OSS (H3 image) and Qwen-Image 2.1 DWD.

These read the shipped graph JSON so the Loovie wiring and the vendor recipe
(8-step sigmas, DWD split, decoded pixels) cannot drift apart.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from comfyui_loovie.helpers.model_files import missing_model_files
from comfyui_loovie.models import available_models

WORKFLOWS_DIR = Path(__file__).resolve().parents[1] / "workflows"

QWEN_DWD = [
    ("qwen-image-2-1-t2i-dwd", "qwen_image_2_1_t2i_dwd"),
    ("qwen-image-2-1-i2i-dwd", "qwen_image_2_1_i2i_dwd"),
]
P_IMAGE = [
    ("p-image-oss-t2i-int8", "p-image-oss_t2i_int8"),
    ("p-image-oss-i2i-int8", "p-image-oss_i2i_int8"),
]


def _load(filename: str) -> dict[str, Any]:
    return json.loads((WORKFLOWS_DIR / f"{filename}.json").read_text())


def _by_class(workflow: dict[str, Any], class_type: str) -> dict[str, Any]:
    matches = [node for node in workflow.values() if node["class_type"] == class_type]
    assert len(matches) == 1, f"expected one {class_type}, found {len(matches)}"
    return matches[0]


def test_qwen_dwd_models_route_to_the_dwd_workflows() -> None:
    models = available_models(
        {},
        [
            "qwen-image-2-1-t2i-turbo",
            "qwen-image-2-1-i2i-turbo",
            *(name for name, _ in QWEN_DWD),
            *(name for name, _ in P_IMAGE),
        ],
    )
    qwen = next(m for m in models if m.id == "qwen-image-2.1")
    assert [v.id for v in qwen.variants] == ["turbo", "dwd"]
    assert qwen.workflows[("t2i", "dwd")] == "qwen-image-2-1-t2i-dwd"
    assert qwen.workflows[("i2i", "dwd")] == "qwen-image-2-1-i2i-dwd"


def test_p_image_oss_is_an_eight_reference_image_model() -> None:
    models = available_models({}, [*(name for name, _ in QWEN_DWD), *(name for name, _ in P_IMAGE)])
    p_image = next(m for m in models if m.id == "p-image-oss")
    assert p_image.modality == "image"
    assert set(p_image.capabilities) == {"t2i", "i2i"}
    assert p_image.reference_count == 8
    assert p_image.workflows[("t2i", "int8")] == "p-image-oss-t2i-int8"
    assert p_image.workflows[("i2i", "int8")] == "p-image-oss-i2i-int8"


def test_qwen_dwd_graph_splits_the_last_step() -> None:
    for _name, filename in QWEN_DWD:
        workflow = _load(filename)
        head = _by_class(workflow, "PrunaLoadDWDHead")
        assert head["inputs"]["dwd_name"] == "p_q_image_2.1_dwd_comfyui_bf16.safetensors"

        split = _by_class(workflow, "SplitSigmas")
        assert split["inputs"]["step"] == 7

        sampler = _by_class(workflow, "SamplerCustomAdvanced")
        decode = _by_class(workflow, "PrunaDWDDecode")
        # The sampler takes high_sigmas, the DWD decode takes low_sigmas, and no
        # VAE decode exists in the graph at all.
        assert sampler["inputs"]["sigmas"] == [split_id(workflow), 0]
        assert decode["inputs"]["sigmas"] == [split_id(workflow), 1]
        assert decode["inputs"]["latent"] == [sampler_id(workflow), 0]
        assert not any(n["class_type"] == "VAEDecode" for n in workflow.values())

        save = _by_class(workflow, "SaveImage")
        assert save["inputs"]["images"] == [decode_id(workflow), 0]


def split_id(workflow: dict[str, Any]) -> str:
    return next(k for k, v in workflow.items() if v["class_type"] == "SplitSigmas")


def sampler_id(workflow: dict[str, Any]) -> str:
    return next(k for k, v in workflow.items() if v["class_type"] == "SamplerCustomAdvanced")


def decode_id(workflow: dict[str, Any]) -> str:
    return next(k for k, v in workflow.items() if v["class_type"] == "PrunaDWDDecode")


def test_p_image_graph_uses_the_p_h3_conditioning_and_eight_steps() -> None:
    for _name, filename in P_IMAGE:
        workflow = _load(filename)
        conditioning = _by_class(workflow, "PH3ImageConditioning")
        assert conditioning["inputs"]["clip"] == ["21", 0]
        assert conditioning["inputs"]["vae"] == ["22", 0]

        shift = _by_class(workflow, "MiniMaxH3SigmaShift")
        assert shift["inputs"]["shift_video"] == 1.0
        assert shift["inputs"]["shift_audio"] == 1.0

        sigmas = _by_class(workflow, "ManualSigmas")["inputs"]["sigmas"]
        assert sigmas.count(",") == 8, sigmas

        unet = _by_class(workflow, "UNETLoader")["inputs"]["unet_name"]
        assert unet == "p-h3-image_int8_convrot.safetensors"


def test_p_image_i2i_wires_eight_reference_slots() -> None:
    workflow = _load("p-image-oss_i2i_int8")
    conditioning = _by_class(workflow, "PH3ImageConditioning")
    for index in range(1, 9):
        assert conditioning["inputs"][f"images.image_{index}"] == ["12", 2 * index + 3]


def test_dwd_head_is_a_tracked_model_file() -> None:
    graph = {
        "1": {
            "class_type": "PrunaLoadDWDHead",
            "inputs": {"dwd_name": "p_q_image_2.1_dwd_comfyui_bf16.safetensors", "model": ["2", 0]},
        }
    }
    missing = missing_model_files(graph, listing={"dwd": set()})
    assert [item.filename for item in missing] == [
        "p_q_image_2.1_dwd_comfyui_bf16.safetensors"
    ]
    assert missing[0].folders == ("dwd",)
