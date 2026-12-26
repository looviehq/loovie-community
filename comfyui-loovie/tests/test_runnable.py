"""Workflows whose nodes or packages are missing are not offered."""

from __future__ import annotations

import sys
import types

import pytest

from comfyui_loovie import runnable
from comfyui_loovie.capabilities import build_capabilities_manifest
from comfyui_loovie.workflow_manager import WorkflowManager


def _every_node_type(manager: WorkflowManager) -> set[str]:
    return {
        node["class_type"]
        for name in manager.config["workflows"]
        for node in manager.load_workflow(name).values()
        if isinstance(node, dict) and "class_type" in node
    } | {"CodecOPSDRef2VAEncode"}


def _run_inside_comfy(monkeypatch: pytest.MonkeyPatch, node_types: set[str]) -> None:
    module = types.ModuleType("nodes")
    module.NODE_CLASS_MAPPINGS = dict.fromkeys(node_types, object)  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "nodes", module)


def test_speech_is_not_offered_without_voxcpm(monkeypatch: pytest.MonkeyPatch) -> None:
    manager = WorkflowManager.get_instance()
    _run_inside_comfy(monkeypatch, _every_node_type(manager))
    monkeypatch.setattr(runnable, "_has_package", lambda name: name != "voxcpm")

    names = manager.get_workflow_names()
    manifest = build_capabilities_manifest(names, "test", manager.config)

    assert "voxcpm2-t2sp-design" not in names
    assert "speech" not in manifest["models"]
    assert "sfx" in manifest["models"]


def test_a_missing_node_pack_hides_only_its_workflows(monkeypatch: pytest.MonkeyPatch) -> None:
    manager = WorkflowManager.get_instance()
    every_name = manager.get_workflow_names()
    _run_inside_comfy(monkeypatch, _every_node_type(manager) - {"CodecOPSDRef2VAEncode"})
    monkeypatch.setattr(runnable, "_has_package", lambda name: True)

    hidden = set(every_name) - set(manager.get_workflow_names())

    assert hidden
    assert all("codecopsd" in name for name in hidden)


def test_everything_is_listed_outside_comfy(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delitem(sys.modules, "nodes", raising=False)
    manager = WorkflowManager.get_instance()

    assert manager.get_workflow_names() == list(manager.config["workflows"])
