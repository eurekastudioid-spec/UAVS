"""Pydantic contracts for Visual Studio (PHASE 5)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

CameraMotion = Literal[
    "none",
    "ken-burns",
    "zoom-in",
    "zoom-out",
    "pan-left",
    "pan-right",
    "pan-up",
    "pan-down",
]
TransitionKind = Literal["none", "fade"]
VisualizerModel = Literal["off", "waveform", "bars", "spectrum"]
VisualizerPosition = Literal["top", "center", "bottom"]


class VisualSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    camera: CameraMotion = "none"
    cameraStrength: float = Field(default=1.15, ge=1.0, le=2.0)
    brightness: float = Field(default=0.0, ge=-1.0, le=1.0)
    contrast: float = Field(default=1.0, ge=0.0, le=2.0)
    saturation: float = Field(default=1.0, ge=0.0, le=3.0)
    transition: TransitionKind = "none"
    transitionDuration: float = Field(default=0.5, ge=0.0, le=2.0)
    loopVideos: bool = False
    visualizer: VisualizerModel = "off"
    visualizerColor: str = Field(default="#38bdf8", pattern=r"^#[0-9a-fA-F]{6}$")
    visualizerPosition: VisualizerPosition = "bottom"
    visualizerOpacity: float = Field(default=0.7, ge=0.0, le=1.0)
