"""Persistent keyframe generation settings for fpack compositions."""

import hashlib
import json
import math
import os
from copy import deepcopy
from pathlib import Path
from tempfile import NamedTemporaryFile

import yaml

MANIFEST_NAME = "footprint_manifest.yaml"
SPATIAL_DEFAULTS = {
    "cropped_positions": [0.5],
    "uncropped_positions": [0.5],
    "scale": [1.0],
}


def composition_identifier(photos: list[dict], assignment: dict) -> str:
    """Keep the exact existing PDF naming convention."""
    source_paths = sorted(
        str(photos[i]["source"]["original_image_path"])
        for i in assignment["photos"]
    )
    digest = hashlib.sha256(json.dumps(source_paths).encode()).hexdigest()[:16]
    return f"{Path(source_paths[0]).stem}_{digest}"


def validate_spatial_array(name: str, values: list) -> list[float]:
    if not isinstance(values, list) or not values:
        raise ValueError(f"{name} must be a nonempty list")

    result = []
    for value in values:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{name}: expected a numeric value, got {value!r}")
        if not math.isfinite(value) or not 0 <= value <= 1:
            raise ValueError(f"{name}: values must be finite and between 0 and 1")
        if name == "scale" and value == 0:
            raise ValueError("scale must be greater than zero")
        result.append(float(value))
    return result


def resolve_key_frames(entry: dict, filename: str | None = None) -> dict:
    """Resolve inherited parameters, then validate and broadcast spatial arrays."""
    if not isinstance(entry, dict):
        raise ValueError("Composition settings must be a mapping")
    images = entry.get("images", {})
    if not isinstance(images, dict):
        raise ValueError("images overrides must be a mapping")
    override = images.get(filename, {}) if filename is not None else {}
    if not isinstance(override, dict):
        raise ValueError(f"Invalid image override: {filename}")

    resolved = {
        name: validate_spatial_array(name, override.get(name, entry.get(name, default)))
        for name, default in SPATIAL_DEFAULTS.items()
    }
    count = max(map(len, resolved.values()))
    for name, values in resolved.items():
        if len(values) == 1:
            resolved[name] = values * count
        elif len(values) != count:
            raise ValueError(f"{name}: expected 1 or {count} elements, got {len(values)}")
    return resolved


def scale_direction(values: list) -> int:
    values = validate_spatial_array("scale", values)
    return (values[-1] > values[0]) - (values[-1] < values[0])


def position_direction(entry: dict) -> tuple[float, float]:
    """Net motion in the cropped and uncropped positions."""
    cropped = validate_spatial_array(
        "cropped_positions",
        entry.get("cropped_positions", SPATIAL_DEFAULTS["cropped_positions"]),
    )
    uncropped = validate_spatial_array(
        "uncropped_positions",
        entry.get("uncropped_positions", SPATIAL_DEFAULTS["uncropped_positions"]),
    )
    return cropped[-1] - cropped[0], uncropped[-1] - uncropped[0]


def load_manifest(path: Path) -> dict:
    if not path.exists():
        return {"compositions": {}}
    with path.open(encoding="utf-8") as stream:
        manifest = yaml.safe_load(stream)
    if not isinstance(manifest, dict) or not isinstance(manifest.get("compositions"), dict):
        raise ValueError(f"Invalid footprint manifest: {path}")
    return manifest


def save_manifest(path: Path, manifest: dict) -> None:
    """Replace atomically, so an interrupted write cannot truncate the manifest."""
    temporary_path = None
    try:
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent,
            prefix=".footprint_manifest-", suffix=".yaml", delete=False,
        ) as stream:
            temporary_path = Path(stream.name)
            yaml.safe_dump(manifest, stream, sort_keys=False, allow_unicode=True)
        os.replace(temporary_path, path)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def initialize_manifest(context: dict, config: dict, output_directory: Path) -> dict:
    """Initialize missing entries, preserving existing entries and processing order."""
    output_directory = Path(output_directory)
    output_directory.mkdir(parents=True, exist_ok=True)
    path = output_directory / MANIFEST_NAME
    manifest = load_manifest(path)
    entries = manifest["compositions"]
    settings = config.get("key_frames", {})
    if not isinstance(settings, dict):
        raise ValueError("key_frames must be a mapping")

    defaults = {
        name: validate_spatial_array(name, settings.get(name, default))
        for name, default in SPATIAL_DEFAULTS.items()
    }
    resolve_key_frames(defaults)
    alternate = settings.get("alternate_scale", True)
    if not isinstance(alternate, bool):
        raise ValueError("alternate_scale must be a boolean")
    alternate_position = settings.get("alternate_position", True)
    if not isinstance(alternate_position, bool):
        raise ValueError("alternate_position must be a boolean")

    photos = context["photos"]
    previous_direction = 0
    previous_position = (0.0, 0.0)
    created = 0
    for assignments in context["fpack"]["assignments"].values():
        for assignment in assignments:
            identifier = composition_identifier(photos, assignment)
            assignment["composition_id"] = identifier
            filenames = [
                Path(photos[i]["source"]["original_image_path"]).name
                for i in assignment["photos"]
            ]
            if len(filenames) != len(set(filenames)):
                raise ValueError(f"Ambiguous source filenames in {identifier}")

            if identifier not in entries:
                entry = {
                    "layout": assignment["template"],
                    "source_images": filenames,
                    **deepcopy(defaults),
                }
                direction = scale_direction(entry["scale"])
                if alternate and direction and direction == previous_direction:
                    entry["scale"].reverse()

                # Reverse the position arrays together if their net motion
                # points in the same half-plane as the preceding moving
                # composition. Keep each trajectory intact and skip entries
                # without net motion, independently of scale alternation.
                dx, dy = position_direction(entry)
                px, py = previous_position
                if alternate_position and dx * px + dy * py > 0.0:
                    entry["cropped_positions"].reverse()
                    entry["uncropped_positions"].reverse()

                for name in ("interval_weights", "clip_duration"):
                    if name in settings:
                        entry[name] = deepcopy(settings[name])
                entries[identifier] = entry
                created += 1

            entry = entries[identifier]
            if not isinstance(entry, dict):
                raise ValueError(f"Invalid manifest entry: {identifier}")
            direction = scale_direction(entry.get("scale", SPATIAL_DEFAULTS["scale"]))
            if direction:
                previous_direction = direction
            if alternate_position:
                movement = position_direction(entry)
                if movement != (0.0, 0.0):
                    previous_position = movement

            # A preserved PDF is authoritative. Validate generation parameters
            # only when they are needed to create a missing PDF.
            if not (output_directory / f"{identifier}.pdf").exists():
                for filename in filenames:
                    try:
                        resolve_key_frames(entry, filename)
                    except ValueError as exc:
                        raise ValueError(f"{identifier}/{filename}: {exc}") from exc

    if created or not path.exists():
        save_manifest(path, manifest)

    context["fpack"]["manifest_path"] = str(path)
    print(f"Footprint manifest: {created} new compositions; {len(entries)} total")
    return manifest
