"""FFmpeg filter builders for visual effects (PHASE 5)."""

from __future__ import annotations

from typing import Any

FPS = 30

CAMERA_MOTIONS = frozenset(
    {
        "none",
        "ken-burns",
        "zoom-in",
        "zoom-out",
        "pan-left",
        "pan-right",
        "pan-up",
        "pan-down",
    }
)

VISUALIZER_MODELS = frozenset({"off", "waveform", "bars", "spectrum"})


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def build_camera_filter(
    motion: str,
    strength: float,
    width: int,
    height: int,
    duration: float,
    fps: int = FPS,
) -> str:
    """Return a zoompan filter for a camera motion, or an empty string."""
    if motion not in CAMERA_MOTIONS or motion == "none":
        return ""
    zoom = _clamp(strength, 1.0, 2.0)
    frames = max(1, round(max(duration, 0.04) * fps))
    progress = f"min(1,on/{frames})"
    inverse = f"(1-{progress})"

    if motion == "ken-burns":
        zexpr = f"1+({zoom}-1)*{progress}"
        xexpr = f"(iw-iw/zoom)*0.5*{progress}"
        yexpr = "ih/2-(ih/zoom/2)"
    elif motion == "zoom-in":
        zexpr = f"1+({zoom}-1)*{progress}"
        xexpr = "iw/2-(iw/zoom/2)"
        yexpr = "ih/2-(ih/zoom/2)"
    elif motion == "zoom-out":
        zexpr = f"max(1,{zoom}-({zoom}-1)*{progress})"
        xexpr = "iw/2-(iw/zoom/2)"
        yexpr = "ih/2-(ih/zoom/2)"
    elif motion == "pan-left":
        zexpr = f"{zoom}"
        xexpr = f"(iw-iw/zoom)*{inverse}"
        yexpr = "ih/2-(ih/zoom/2)"
    elif motion == "pan-right":
        zexpr = f"{zoom}"
        xexpr = f"(iw-iw/zoom)*{progress}"
        yexpr = "ih/2-(ih/zoom/2)"
    elif motion == "pan-up":
        zexpr = f"{zoom}"
        xexpr = "iw/2-(iw/zoom/2)"
        yexpr = f"(ih-ih/zoom)*{inverse}"
    else:  # pan-down
        zexpr = f"{zoom}"
        xexpr = "iw/2-(iw/zoom/2)"
        yexpr = f"(ih-ih/zoom)*{progress}"

    return (
        f"zoompan=z='{zexpr}':x='{xexpr}':y='{yexpr}':"
        f"d=1:s={width}x{height}:fps={fps}"
    )


def build_color_filter(brightness: float, contrast: float, saturation: float) -> str:
    """Return an eq filter when color grading differs from neutral defaults."""
    if abs(brightness) < 1e-6 and abs(contrast - 1.0) < 1e-6 and abs(saturation - 1.0) < 1e-6:
        return ""
    return (
        f"eq=brightness={_clamp(brightness, -1.0, 1.0):.3f}:"
        f"contrast={_clamp(contrast, 0.0, 2.0):.3f}:"
        f"saturation={_clamp(saturation, 0.0, 3.0):.3f}"
    )


def build_visual_chain(
    settings: dict[str, Any], width: int, height: int, duration: float, fps: int = FPS
) -> str:
    """Return the per-segment filter chain before concat."""
    filters = [
        f"scale={width}:{height}:force_original_aspect_ratio=decrease",
        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2",
        "setsar=1",
        f"fps={fps}",
    ]

    camera = build_camera_filter(
        str(settings.get("camera", "none")),
        float(settings.get("cameraStrength", 1.15)),
        width,
        height,
        duration,
        fps,
    )
    if camera:
        filters.append(camera)

    color = build_color_filter(
        float(settings.get("brightness", 0.0)),
        float(settings.get("contrast", 1.0)),
        float(settings.get("saturation", 1.0)),
    )
    if color:
        filters.append(color)

    if settings.get("transition", "none") == "fade" and duration >= 0.2:
        fade_duration = min(float(settings.get("transitionDuration", 0.5)), duration / 2)
        if fade_duration > 0:
            filters.append(f"fade=t=in:st=0:d={fade_duration:.3f}")
            filters.append(f"fade=t=out:st={max(0.0, duration - fade_duration):.3f}:d={fade_duration:.3f}")

    filters.append("format=yuv420p")
    return ",".join(filters)


def _normalize_color(color: str) -> str:
    value = color.strip().lstrip("#")
    if len(value) != 6:
        return "38bdf8"
    try:
        int(value, 16)
    except ValueError:
        return "38bdf8"
    return value.lower()


def build_visualizer_source(
    model: str,
    color: str,
    opacity: float,
    width: int,
    height: int,
    fps: int = FPS,
) -> tuple[str, int]:
    """Return the visualizer filter chain and its overlay y position.

    The returned chain expects an audio stream and outputs a transparent RGBA
    video stream.
    """
    viz_height = max(2, round(height * 0.2 / 2) * 2)
    rgb = _normalize_color(color)
    if model == "bars":
        source = f"showfreqs=s={width}x{viz_height}:mode=bar:colors=0x{rgb}:fscale=log"
    elif model == "spectrum":
        source = (
            f"showspectrum=s={width}x{viz_height}:mode=combined:slide=scroll:"
            "color=intensity:scale=log"
        )
    else:
        source = f"showwaves=s={width}x{viz_height}:mode=cline:colors=0x{rgb}:rate={fps}"

    alpha = _clamp(opacity, 0.0, 1.0)
    chain = (
        f"{source},format=rgba,colorkey=black:0.01:0.0,"
        f"colorchannelmixer=aa={alpha:.2f}"
    )
    return chain, viz_height


def visualizer_y(position: str, height: int, viz_height: int) -> int:
    """Return the overlay y coordinate for a visualizer position."""
    if position == "top":
        return 0
    if position == "center":
        return max(0, (height - viz_height) // 2)
    return max(0, height - viz_height)
