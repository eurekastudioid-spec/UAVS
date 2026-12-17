"""Visual effects for PHASE 5.

Builds FFmpeg filter fragments for camera motion, color grading, transitions,
video looping, and audio-reactive visualizers. No mock effects: each option is
translated into a real FFmpeg filter that the render job runs.
"""

from .filters import (
    build_camera_filter,
    build_color_filter,
    build_visual_chain,
    build_visualizer_source,
    visualizer_y,
)

__all__ = [
    "build_camera_filter",
    "build_color_filter",
    "build_visual_chain",
    "build_visualizer_source",
    "visualizer_y",
]
