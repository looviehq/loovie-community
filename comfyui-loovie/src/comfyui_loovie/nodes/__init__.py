"""Loovie-category custom nodes used by the shipped workflows.

Each node is a small adapter between the JSON request body and a
diffusion graph. The route layer scans the workflow JSON by
`class_type` and injects request fields into these nodes (`prompt`,
`aspect_ratio`, `image_urls`, `loras`, video settings) before the
graph is submitted to ComfyUI's queue.
"""

from __future__ import annotations

from .loovie_audio_gate import LoovieAudioGate
from .loovie_audio_input import LoovieAudioInput
from .loovie_avatar_audio import LoovieAvatarAudio
from .loovie_cover_audio import LoovieCoverAudio
from .loovie_h3_reference import LoovieH3ReferenceToVideo
from .loovie_h3_reference_codecopsd import LoovieH3ReferenceToVideoCodecOPSD
from .loovie_image_input import LoovieImageInput
from .loovie_lora_stack import LoovieLoraStack
from .loovie_moss_sfx import LoovieMossSfx
from .loovie_music_input import LoovieMusicInput
from .loovie_reference_sheet import LoovieReferenceSheet
from .loovie_reference_video_input import LoovieReferenceVideoInput
from .loovie_settings import LoovieSettings
from .loovie_sfx_input import LoovieSfxInput
from .loovie_speech_input import LoovieSpeechInput
from .loovie_text_input import LoovieTextInput
from .loovie_video_edit import LoovieVideoEdit
from .loovie_video_extend import LoovieVideoExtend, LoovieVideoExtendTrim
from .loovie_video_input import LoovieVideoInput
from .loovie_video_settings import LoovieVideoSettings
from .loovie_voxcpm_tts import LoovieVoxCPMTTS

NODE_CLASS_MAPPINGS: dict[str, type] = {
    "LoovieSettings": LoovieSettings,
    "LoovieTextInput": LoovieTextInput,
    "LoovieImageInput": LoovieImageInput,
    "LoovieAudioInput": LoovieAudioInput,
    "LoovieCoverAudio": LoovieCoverAudio,
    "LoovieAvatarAudio": LoovieAvatarAudio,
    "LoovieH3ReferenceToVideo": LoovieH3ReferenceToVideo,
    "LoovieH3ReferenceToVideoCodecOPSD": LoovieH3ReferenceToVideoCodecOPSD,
    "LoovieLoraStack": LoovieLoraStack,
    "LoovieVideoSettings": LoovieVideoSettings,
    "LoovieVideoInput": LoovieVideoInput,
    "LoovieVideoEdit": LoovieVideoEdit,
    "LoovieVideoExtend": LoovieVideoExtend,
    "LoovieVideoExtendTrim": LoovieVideoExtendTrim,
    "LoovieReferenceSheet": LoovieReferenceSheet,
    "LoovieReferenceVideoInput": LoovieReferenceVideoInput,
    "LoovieAudioGate": LoovieAudioGate,
    "LoovieMusicInput": LoovieMusicInput,
    "LoovieSfxInput": LoovieSfxInput,
    "LoovieSpeechInput": LoovieSpeechInput,
    "LoovieVoxCPMTTS": LoovieVoxCPMTTS,
    "LoovieMossSfx": LoovieMossSfx,
}

NODE_DISPLAY_NAME_MAPPINGS: dict[str, str] = {
    "LoovieSettings": "Loovie Settings",
    "LoovieTextInput": "Loovie Text Input",
    "LoovieImageInput": "Loovie Image Input",
    "LoovieAudioInput": "Loovie Audio Input",
    "LoovieCoverAudio": "Loovie Cover Audio",
    "LoovieAvatarAudio": "Loovie Avatar Audio",
    "LoovieH3ReferenceToVideo": "Loovie H3 Reference to Video",
    "LoovieH3ReferenceToVideoCodecOPSD": "Loovie H3 Reference to Video (CodecOPSD)",
    "LoovieLoraStack": "Loovie LoRA Stack",
    "LoovieVideoSettings": "Loovie Video Settings",
    "LoovieVideoInput": "Loovie Video Input",
    "LoovieVideoEdit": "Loovie Video Edit",
    "LoovieVideoExtend": "Loovie Video Extend",
    "LoovieVideoExtendTrim": "Loovie Video Extend Trim",
    "LoovieReferenceSheet": "Loovie Reference Sheet",
    "LoovieReferenceVideoInput": "Loovie Reference Video Input",
    "LoovieAudioGate": "Loovie Audio Gate",
    "LoovieMusicInput": "Loovie Music Input",
    "LoovieSfxInput": "Loovie SFX Input",
    "LoovieSpeechInput": "Loovie Speech Input",
    "LoovieVoxCPMTTS": "Loovie VoxCPM2 TTS",
    "LoovieMossSfx": "Loovie MOSS SoundEffect",
}

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS"]
