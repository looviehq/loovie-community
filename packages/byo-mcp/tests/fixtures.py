"""Capability manifest fixtures spanning the contract's shapes."""

from __future__ import annotations

from typing import Any


def all_capabilities() -> dict[str, Any]:
    """Every modality, two image models, an H3-style and an LTX-style video model."""
    return {
        "schemaVersion": 3,
        "version": "0.6.0",
        "hardware": {"gpuName": "RTX 5090", "vramGb": 32},
        "models": {
            "images": [
                {
                    "id": "qwen-image-2.1",
                    "label": "Qwen-Image 2.1",
                    "default": True,
                    "recommended": True,
                    "capabilities": ["t2i", "i2i"],
                    "referenceCount": 4,
                    "resolution": ["1K", "2K"],
                    "aspectRatios": ["auto", "1:1", "16:9", "9:16"],
                    "variants": [
                        {"id": "turbo", "label": "Turbo", "default": True},
                        {"id": "base", "label": "Base"},
                    ],
                    "bbox": True,
                    "promptCharLimit": 3000,
                },
                {
                    "id": "ideogram-4.6",
                    "label": "Ideogram 4.6",
                    "capabilities": ["t2i"],
                    "referenceCount": 0,
                    "resolution": ["1K"],
                    "aspectRatios": ["1:1"],
                    "variants": [{"id": "default", "label": "Default", "default": True}],
                    "promptCharLimit": 1000,
                },
            ],
            "ss_videos": [
                {
                    "id": "pika-h3-flex",
                    "label": "Pika H3 Flex",
                    "default": True,
                    "capabilities": ["t2v", "i2v", "fl2v", "ref2v", "extend"],
                    "referenceCount": 1,
                    "maxReferenceImages": 2,
                    "maxReferenceAudios": 2,
                    "maxReferenceVideos": 2,
                    "referencesExcludeFrames": True,
                    "maxSourceVideoSeconds": 15,
                    "extendMaxDurationSeconds": 12,
                    "extendMaxReferenceImages": 2,
                    "maxContextSeconds": 3,
                    "resolution": ["480p", "768p"],
                    "aspectRatios": ["auto", "16:9"],
                    "durations": [5, 8],
                    "audio": "optional",
                    "variants": [
                        {"id": "official", "label": "Official", "default": True},
                        {
                            "id": "turbo",
                            "label": "Turbo",
                            "draft": True,
                            "capabilities": ["t2v", "i2v"],
                        },
                    ],
                    "promptCharLimit": 3000,
                },
                {
                    "id": "ltx-2.5",
                    "label": "LTX 2.5",
                    "capabilities": [
                        "t2v",
                        "i2v",
                        "fl2v",
                        "ref2v",
                        "edit",
                        "retake",
                        "extend",
                        "motion",
                        "upscale",
                    ],
                    "referenceCount": 1,
                    "maxReferenceImages": 4,
                    "referencesExcludeFrames": True,
                    "maxSourceVideoSeconds": 21,
                    "retakeMaxDurationSeconds": 16,
                    "maxContextSeconds": 20,
                    "cameraMotions": ["static", "dolly_in", "pan_left"],
                    "supportsKeepOriginalAudio": True,
                    "upscaleResolutions": ["1080p", "2K"],
                    "resolution": ["540p", "720p", "1080p"],
                    "aspectRatios": ["auto", "16:9"],
                    "durations": [4, 6, 8],
                    "audio": "optional",
                    "variants": [{"id": "fast", "default": True}],
                    "promptCharLimit": 3000,
                },
            ],
            "music": [
                {
                    "id": "yue2",
                    "label": "YuE2",
                    "default": True,
                    "capabilities": ["t2m"],
                    "variants": [{"id": "fast", "label": "Fast", "default": True}],
                    "maxDurationSeconds": 240,
                    "supportsVocals": True,
                    "supportsInstrumental": True,
                    "promptCharLimit": 2000,
                },
                {
                    "id": "ace-music-flash",
                    "label": "ACE Music v1 Flash",
                    "capabilities": ["t2m"],
                    "variants": [
                        {"id": "flash", "label": "Flash", "default": True},
                        {"id": "cover", "label": "Cover"},
                    ],
                    "maxDurationSeconds": 180,
                    "supportsVocals": True,
                    "supportsInstrumental": False,
                    "supportsScore": True,
                    "supportsCover": True,
                    "promptCharLimit": 2000,
                },
            ],
            "sfx": [
                {
                    "id": "stable-audio-3",
                    "label": "Stable Audio 3",
                    "default": True,
                    "capabilities": ["t2s"],
                    "variants": [{"id": "small", "label": "Small", "default": True}],
                    "maxDurationSeconds": 60,
                    "supportsNegativePrompt": True,
                    "promptCharLimit": 2000,
                }
            ],
            "speech": [
                {
                    "id": "voxcpm2",
                    "label": "VoxCPM2",
                    "default": True,
                    "capabilities": ["t2sp"],
                    "variants": [
                        {"id": "design", "label": "Voice design", "default": True},
                        {"id": "clone", "label": "Voice clone"},
                    ],
                    "maxDurationSeconds": 120,
                    "supportsVoiceDesign": True,
                    "supportsVoiceClone": True,
                    "maxReferenceAudioSeconds": 60,
                    "promptCharLimit": 2000,
                }
            ],
            "stories": [
                {
                    "id": "h3-motion-story",
                    "label": "H3 Motion Context Story",
                    "default": True,
                    "capabilities": ["t2v"],
                    "resolution": ["480p"],
                    "aspectRatios": ["16:9", "9:16", "1:1"],
                    "maxDurationSeconds": 120,
                    "minDurationSeconds": 5,
                    "promptCharLimit": 3000,
                    "variants": [
                        {"id": "official", "label": "Official", "default": True},
                        {"id": "turbo", "label": "Turbo", "draft": True},
                    ],
                }
            ],
        },
    }


def image_only_capabilities() -> dict[str, Any]:
    return {
        "schemaVersion": 3,
        "version": "0.1.0",
        "models": {
            "images": [
                {
                    "id": "solo-image",
                    "label": "Solo Image",
                    "default": True,
                    "capabilities": ["t2i"],
                    "referenceCount": 0,
                    "resolution": ["1K"],
                    "aspectRatios": ["auto"],
                    "variants": [{"id": "fast", "default": True}],
                }
            ]
        },
    }


def empty_capabilities() -> dict[str, Any]:
    return {"schemaVersion": 3, "models": {}}
