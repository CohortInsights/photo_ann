"""Generate one independently animated MP4 per fpack composition."""
import math
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

import cv2

from util.movie_render import PreparedComposition


def seconds_to_frames(seconds: float, fps: float) -> int:
    return max(1, int(seconds * fps + 0.5))


def positive_number(value, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"movie {name} must be numeric")
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f"movie {name} must be finite and positive")
    return float(value)


def validate_config(config: dict) -> dict:
    output_directory = config.get("output_directory")
    if not isinstance(output_directory, str) or not output_directory:
        raise ValueError("movie requires output_directory")

    fps = positive_number(config.get("fps", 30), "fps")
    duration = positive_number(config.get("clip_duration", 6.0), "clip_duration")
    codec = config.get("codec", "avc1")
    if not isinstance(codec, str) or len(codec) != 4:
        raise ValueError("movie codec must be a four-character codec")

    interpolation = config.get("interpolation", "linear")
    if interpolation not in ("linear", "smoothstep"):
        raise ValueError("movie interpolation must be linear or smoothstep")

    frame = config.get("frame", {"width": 1920, "height": 1080})
    if not isinstance(frame, dict):
        raise ValueError("movie frame must be a mapping")
    width, height = frame.get("width"), frame.get("height")
    if any(type(v) is not int or v <= 0 or v % 2 for v in (width, height)):
        raise ValueError("movie frame width and height must be positive even integers")

    return dict(output_directory=Path(output_directory), fps=fps,
                clip_duration=duration, codec=codec, interpolation=interpolation,
                width=width, height=height)


def preserved_clip(output_path: Path) -> dict:
    """Describe an existing clip without opening or decoding it."""
    return {
        "status": "preserved",
        "output_path": str(output_path),
    }


def write_clip(data: dict, output_path: Path, settings: dict) -> dict:
    if output_path.is_file():
        return preserved_clip(output_path)
    if output_path.exists() or output_path.is_symlink():
        raise ValueError(f"Movie output path is not a regular file: {output_path}")

    fps = settings["fps"]
    duration = data.get("clip_duration")
    if duration is None:
        duration = settings["clip_duration"]
    duration = positive_number(duration, "composition clip_duration")
    count = seconds_to_frames(duration, fps)
    width, height = settings["width"], settings["height"]
    codec = settings["codec"]

    # Write to a temporary MP4 in the destination directory. If the encoder
    # or renderer fails, preserve any existing successful clip.
    with NamedTemporaryFile(
        dir=output_path.parent, prefix=f".{output_path.stem}-",
        suffix=".mp4", delete=False,
    ) as temporary:
        temporary_path = Path(temporary.name)

    try:
        with PreparedComposition(data, width, height) as prepared:
            writer = cv2.VideoWriter(
                str(temporary_path),
                cv2.VideoWriter_fourcc(*codec),
                fps,
                (width, height),
            )
            try:
                if not writer.isOpened():
                    raise RuntimeError(
                        f"Unable to open movie writer for {output_path} using {codec}"
                    )
                # Include the exact first and last keyframe. A single-frame
                # clip uses the first position; stationary cells never move.
                for n in range(count):
                    progress = n / (count - 1) if count > 1 else 0.0
                    rgb = prepared.render(progress, settings["interpolation"])
                    writer.write(cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))
            finally:
                writer.release()

        if not temporary_path.is_file() or temporary_path.stat().st_size == 0:
            raise RuntimeError(f"Movie writer did not produce a file: {output_path}")
        # Atomically publish a complete file without replacing an existing
        # clip, including one created by another process while rendering.
        # Both paths are in the same output directory.
        try:
            os.link(temporary_path, output_path)
        except FileExistsError:
            if output_path.is_file():
                return preserved_clip(output_path)
            raise
    finally:
        temporary_path.unlink(missing_ok=True)

    return {
        "status": "exported",
        "output_path": str(output_path),
        "frames": count,
        "duration": count / fps,
    }


def process(context: dict, config: dict) -> None:
    settings = validate_config(config)
    photos = context.get("photos", [])
    if not photos:
        raise ValueError("movie requires at least one fpack composition")

    callbacks = [photo.get("keyframe_data_callback") for photo in photos]
    if not all(callable(callback) for callback in callbacks):
        raise ValueError("movie requires fpack keyframe-data callbacks for every composition")

    # The still annotation stage does not yet expose a reusable overlay layer.
    # Fail clearly rather than silently dropping annotations in the clips.
    annotation_config = context.get("pipeline", {}).get("draw_annotations")
    if annotation_config is not None and annotation_config.get("enabled", True):
        raise ValueError(
            "Disable draw_annotations for movie generation; "
            "stationary movie annotation overlays are not implemented yet"
        )

    output_directory = settings["output_directory"]
    output_directory.mkdir(parents=True, exist_ok=True)
    results = []
    seen = set()

    for index, (photo, callback) in enumerate(zip(photos, callbacks), start=1):
        data = callback()
        identifier = data["composition_id"]
        if (
            not isinstance(identifier, str)
            or not identifier
            or Path(identifier).name != identifier
            or identifier in seen
        ):
            raise ValueError(f"Invalid or duplicate movie composition identifier: {identifier}")
        seen.add(identifier)
        path = output_directory / f"{identifier}.mp4"

        if path.is_file():
            print(f"Preserving movie clip {index}/{len(photos)}: {path.name}", flush=True)
            result = preserved_clip(path)
        else:
            print(f"Rendering movie clip {index}/{len(photos)}: {path.name}", flush=True)
            result = write_clip(data, path, settings)
            if result["status"] == "exported":
                print(f"  Completed: {result['frames']} frames", flush=True)
            else:
                print("  Preserved existing clip", flush=True)

        photo.setdefault("processing", {})["movie"] = result
        results.append(result)

    created = [result for result in results if result["status"] == "exported"]
    preserved = len(results) - len(created)
    context["movie"] = {
        "output_directory": str(output_directory),
        "clips": len(results),
        "created": len(created),
        "preserved": preserved,
        "width": settings["width"],
        "height": settings["height"],
        "fps": settings["fps"],
        "codec": settings["codec"],
        "interpolation": settings["interpolation"],
        # Do not guess frame count/duration for an existing clip, which might
        # have been created with different settings. These totals are new work.
        "frames": sum(result["frames"] for result in created),
        "duration": sum(result["duration"] for result in created),
        "files": results,
    }
    if config.get("report", False):
        print("\nMovie summary:")
        print(f"  Output directory: {output_directory}")
        print(f"  Clips: {len(results)}")
        print(f"  Created: {len(created)}")
        print(f"  Preserved: {preserved}")
        print(f"  Configured resolution: {settings['width']} x {settings['height']}")
        print(f"  Configured FPS: {settings['fps']:g}")
        print(f"  Configured codec: {settings['codec']}")
        print(f"  Newly rendered frames: {context['movie']['frames']}")
        print(f"  Newly rendered duration: {context['movie']['duration']:.3f} seconds")
