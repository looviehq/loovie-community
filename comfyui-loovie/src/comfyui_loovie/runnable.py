"""Which registered workflows can actually run in this ComfyUI process.

Several models need something the base install does not have: an optional pip
package (VoxCPM2, MOSS SoundEffect), a custom node pack (HyperFlow, CodecOPSD,
Pruna DWD, LongCat) or a newer ComfyUI. Advertising those anyway offers a model
whose every job fails, so their workflows are left out of the registry.

Model weights are not checked here: some download on first use, and
`scripts/check_models.py` reports the rest.
"""

from __future__ import annotations

import importlib.util
import sys
from collections.abc import Collection, Mapping
from typing import Any

# Nodes that import a package only when they first run.
_NODE_PACKAGES = {
    "LoovieVoxCPMTTS": "voxcpm",
    "LoovieMossSfx": "moss_soundeffect_v2",
}

# Loovie adapters that look up another pack's node only when they first run.
_NODE_DEPENDENCIES = {
    "LoovieH3ReferenceToVideoCodecOPSD": "CodecOPSDRef2VAEncode",
}


def installed_node_types() -> Collection[str] | None:
    """Node ids ComfyUI has registered, or None outside a ComfyUI process."""

    # Never import: `nodes` is only ComfyUI's module when ComfyUI loaded it.
    mappings = getattr(sys.modules.get("nodes"), "NODE_CLASS_MAPPINGS", None)
    return mappings or None


def _has_package(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False


def missing_requirements(
    workflow: Mapping[str, Any], node_types: Collection[str]
) -> list[str]:
    """What `workflow` needs that this install does not have."""

    missing: set[str] = set()
    for node in workflow.values():
        if not isinstance(node, Mapping):
            continue
        class_type = node.get("class_type")
        if not isinstance(class_type, str):
            continue
        if class_type not in node_types:
            missing.add(f"node {class_type}")
        dependency = _NODE_DEPENDENCIES.get(class_type)
        if dependency and dependency not in node_types:
            missing.add(f"node {dependency}")
        package = _NODE_PACKAGES.get(class_type)
        if package and not _has_package(package):
            missing.add(f"Python package {package}")
    return sorted(missing)
