import json
import math
from io import BytesIO
from pathlib import Path

import numpy as np
import pymupdf
from PIL import Image, ImageOps

from util.footprint_manifest import composition_identifier

MAX_PREVIEW_DIMENSION = 2000
MAX_PAGE_DIMENSION = 1000.0
LINE_WIDTH = 4.0
PAGE_MARGIN = 24.0
METADATA_NAME = "footprints.json"
COLOR_TOLERANCE = 0.0001
COLORS = (
    (1, 1, 0), (0, 1, 1), (1, 0.4, 0.7),
    (0.4, 1, 0.3), (1, 0.5, 0), (0.7, 0.6, 1),
)


def composition_bounds(frame: dict, footprints: list[dict]) -> tuple:
    extents = [g["source_extent"] for g in footprints]
    extents.extend(rect for g in footprints for rect in g.get("key_frames", []))
    return (
        min([0] + [e["x"] for e in extents]),
        min([0] + [e["y"] for e in extents]),
        max([frame["width"]] + [e["x"] + e["width"] for e in extents]),
        max([frame["height"]] + [e["y"] + e["height"] for e in extents]),
    )


def render_preview(photos: list[dict], footprints: list[dict], bounds: tuple) -> Image.Image:
    x0, y0, x1, y1 = bounds
    scale = MAX_PREVIEW_DIMENSION / max(x1 - x0, y1 - y0)
    width = max(1, round((x1 - x0) * scale))
    height = max(1, round((y1 - y0) * scale))
    sums = np.zeros((height, width, 3), dtype=np.float32)
    counts = np.zeros((height, width), dtype=np.uint32)

    for geometry in footprints:
        photo = photos[geometry["photo_index"]]
        path = photo["source"]["original_image_path"]
        e = geometry["source_extent"]
        left = round((e["x"] - x0) * scale)
        top = round((e["y"] - y0) * scale)
        right = round((e["x"] + e["width"] - x0) * scale)
        bottom = round((e["y"] + e["height"] - y0) * scale)
        if right <= left or bottom <= top:
            continue
        with Image.open(path) as original:
            source_width, source_height = original.size
            orientation = original.getexif().get(274, 1)
            oriented_size = ((source_height, source_width)
                             if orientation in (5, 6, 7, 8)
                             else (source_width, source_height))
            expected = geometry["source"]
            if oriented_size != (expected["width"], expected["height"]):
                raise ValueError(f"Source dimensions changed: {path}")
            original.draft("RGB", (max(1, source_width // 4),
                                   max(1, source_height // 4)))
            image = ImageOps.exif_transpose(original).convert("RGB")
            image = image.resize((right-left, bottom-top), Image.Resampling.LANCZOS)
        sums[top:bottom, left:right] += np.asarray(image)
        counts[top:bottom, left:right] += 1

    np.divide(sums, counts[..., None], out=sums, where=counts[..., None] != 0)
    return Image.fromarray(np.rint(sums).clip(0, 255).astype(np.uint8))


def pdf_rect(rect: dict, transform: dict) -> pymupdf.Rect:
    s = transform["scale"]
    x = rect["x"] * s + transform["translate_x"]
    y = rect["y"] * s + transform["translate_y"]
    return pymupdf.Rect(x, y, x + rect["width"] * s, y + rect["height"] * s)


def key_frame_color(image_index: int, key_frame_index: int, count: int) -> tuple:
    """Use distinct shades of each image's base color."""
    base = COLORS[image_index % len(COLORS)]
    # Lighter keyframes retain the image hue, including the yellow base.
    amount = 0.55 * key_frame_index / max(count - 1, 1)
    return tuple(channel + (1.0 - channel) * amount for channel in base)


def _rgb_color(value) -> tuple | None:
    """Accept only finite, normalized RGB stroke colors."""
    if not isinstance(value, (tuple, list)) or len(value) != 3:
        return None
    if not all(
        isinstance(channel, (int, float))
        and not isinstance(channel, bool)
        and math.isfinite(channel)
        and 0 <= channel <= 1
        for channel in value
    ):
        return None
    return tuple(float(channel) for channel in value)


def _colors_match(first: tuple, second: tuple) -> bool:
    return all(
        math.isclose(a, b, rel_tol=0.0, abs_tol=COLOR_TOLERANCE)
        for a, b in zip(first, second)
    )


def draw_key_frame_label(page, rect, label: str, color: tuple, occupied: list) -> None:
    """Draw a small reference label, offsetting coincident labels as needed."""
    font_size = 10
    width = pymupdf.get_text_length(label, fontname="helv", fontsize=font_size) + 6
    height = 15
    x = max(2, min(rect.x0 + 3, page.rect.width - width - 2))
    y = max(2, min(rect.y0 + 3, page.rect.height - height - 2))

    # Keep labels legible even when generated rectangles share an edge.
    candidates = [(x, y)]
    for step in range(1, int(page.rect.height / height) + 1):
        candidates.extend([(x, y + step * height), (x, y - step * height)])
    for left, top in candidates:
        box = pymupdf.Rect(left, top, left + width, top + height)
        if page.rect.contains(box) and not any(box.intersects(other) for other in occupied):
            break
    else:
        box = pymupdf.Rect(x, y, x + width, y + height)
    occupied.append(box)
    page.draw_rect(box, color=None, fill=(0.12, 0.12, 0.12))
    page.insert_text((box.x0 + 3, box.y0 + 11), label,
                     fontsize=font_size, fontname="helv", color=color)


def write_footprint_pdf(path: Path, photos: list[dict], frame: dict, assignment: dict) -> bool:
    if path.exists():
        return False
    footprints = assignment["footprints"]
    bounds = composition_bounds(frame, footprints)
    x0, y0, x1, y1 = bounds
    scale = (MAX_PAGE_DIMENSION - 2 * PAGE_MARGIN) / max(x1-x0, y1-y0)
    transform = {"scale": scale, "translate_x": PAGE_MARGIN-x0*scale,
                 "translate_y": PAGE_MARGIN-y0*scale}
    preview = render_preview(photos, footprints, bounds)
    data = BytesIO()
    preview.save(data, format="JPEG", quality=95)
    metadata = {"version": 2, "frame": frame, "template": assignment["template"],
                "composition_to_pdf": transform, "footprints": []}
    with pymupdf.open() as doc:
        page = doc.new_page(width=(x1-x0)*scale+2*PAGE_MARGIN,
                            height=(y1-y0)*scale+2*PAGE_MARGIN)
        page.draw_rect(page.rect, color=None, fill=(0.15, 0.15, 0.15))
        page.insert_image(pdf_rect({"x": x0, "y": y0, "width": x1-x0,
                                    "height": y1-y0}, transform),
                          stream=data.getvalue(), keep_proportion=False)
        target = pdf_rect({"x": 0, "y": 0, "width": frame["width"],
                           "height": frame["height"]}, transform)
        page.draw_rect(target, color=(0,0,0), width=4)
        page.draw_rect(target, color=(1,1,1), width=2, dashes="[6 4] 0")

        labels = []
        assigned_colors = {}
        for image_index, geometry in enumerate(footprints):
            photo = photos[geometry["photo_index"]]
            source_path = str(photo["source"]["original_image_path"])
            rectangles = geometry.get("key_frames", [geometry["cell"]])
            record = {**geometry, "original_image_path": source_path, "key_frames": []}
            for key_frame_index, rectangle in enumerate(rectangles):
                label = f"{image_index + 1:02d}-{key_frame_index + 1:02d}"
                identifier = f"footprint-{label}"
                rect = pdf_rect(rectangle, transform)
                color = key_frame_color(image_index, key_frame_index, len(rectangles))
                for other_id, other_color in assigned_colors.items():
                    if _colors_match(color, other_color):
                        raise ValueError(
                            f"Duplicate footprint colors for {other_id} and "
                            f"{identifier}: {path}"
                        )
                assigned_colors[identifier] = color
                annotation = page.add_rect_annot(rect)
                annotation.set_colors(stroke=color)
                annotation.set_border(width=LINE_WIDTH)
                annotation.set_info(title=f"{label} | {Path(source_path).name}",
                                    content=identifier, subject=identifier)
                annotation.update()
                record["key_frames"].append({
                    "index": key_frame_index + 1,
                    "annotation_id": identifier,
                    "rectangle": rectangle,
                    "stroke_color": color,
                })
                labels.append((rect, label, color))
            metadata["footprints"].append(record)

        occupied = []
        for rect, label, color in labels:
            draw_key_frame_label(page, rect, label, color, occupied)

        doc.embfile_add(METADATA_NAME, json.dumps(metadata, indent=2).encode("utf-8"),
                        filename=METADATA_NAME, desc="photo_ann footprint geometry")
        doc.set_metadata({"title": path.stem, "subject": "photo_ann footprint editor"})
        doc.xref_set_key(doc.pdf_catalog(), "OpenAction", "[" + str(page.xref) + " 0 R /Fit]")
        payload = doc.tobytes(garbage=4, deflate=True)
    # Exclusive creation prevents accidental replacement of edited PDFs.
    try:
        with path.open("xb") as output:
            output.write(payload)
    except FileExistsError:
        return False
    return True


def generate_footprint_pdfs(context: dict, output_directory: Path) -> None:
    fpack = context["fpack"]
    photos = context["photos"]
    frame = fpack["layouts"]["frame"]
    output_directory = Path(output_directory)
    output_directory.mkdir(parents=True, exist_ok=True)
    created = skipped = 0
    paths = []
    for assignments in fpack["assignments"].values():
        for assignment in assignments:
            identifier = composition_identifier(photos, assignment)
            path = output_directory / f"{identifier}.pdf"
            if write_footprint_pdf(path, photos, frame, assignment):
                created += 1
            else:
                skipped += 1
            paths.append(str(path))
    fpack["pdf_files"] = paths
    print(f"\nFootprint PDFs: {created} created, {skipped} preserved")
    print(f"  Directory: {output_directory}")


def _read_annotation_centerline(
    payload: bytes,
    xref: int,
    identifier: str,
    path: Path,
) -> pymupdf.Rect:
    """Read one annotation's actual appearance, isolated from all other paths."""
    # Work on a private, in-memory copy of the PDF. Isolating the annotation
    # avoids guessing which baked path belongs to it based on color or overlap.
    with pymupdf.open(stream=payload, filetype="pdf") as doc:
        page = doc[0]
        annotation = page.load_annot(xref)
        bounds = pymupdf.Rect(annotation.rect)
        others = [a.xref for a in page.annots() or () if a.xref != xref]
        for other in others:
            page.delete_annot(page.load_annot(other))

        # Existing image content, frame outlines, and labels cannot be mistaken
        # for the selected footprint after removing the page's content stream.
        doc.xref_set_key(page.xref, "Contents", "null")
        page = doc.reload_page(page)
        doc.bake(annots=True, widgets=False)
        page = doc.reload_page(page)

        # Preserve the previous reader's centerline convention. The annotation
        # /Rect is an enclosing bounds, not necessarily the visible outline.
        tolerance = 0.01
        bounds = pymupdf.Rect(
            bounds.x0 - tolerance, bounds.y0 - tolerance,
            bounds.x1 + tolerance, bounds.y1 + tolerance,
        )
        matches = []
        for drawing in page.get_drawings():
            items = drawing["items"]
            if drawing.get("color") is None:
                continue
            if len(items) != 1 or items[0][0] != "re":
                continue
            rect = pymupdf.Rect(items[0][1])
            if (
                not rect.is_empty
                and all(math.isfinite(value) for value in rect)
                and bounds.contains(rect)
            ):
                matches.append(rect)

        if len(matches) != 1:
            raise ValueError(
                f"Missing or ambiguous centerline for {identifier}: {path}"
            )
        return matches[0]


def _normalize_key_frames(metadata: dict, path: Path) -> dict:
    """Normalize v1 and v2 records; map annotation identifiers to keyframes."""
    version = metadata.get("version")
    if version not in (1, 2):
        raise ValueError(f"Unsupported footprint version {version}: {path}")

    expected = {}
    for geometry in metadata["footprints"]:
        if version == 1:
            # The original static PDFs carry one identifier per image.
            frames = [{
                "index": 1,
                "annotation_id": geometry["annotation_id"],
                "rectangle": dict(geometry["cell"]),
            }]
        else:
            frames = geometry["key_frames"]

        if not isinstance(frames, list) or not frames:
            raise ValueError(f"No keyframe metadata for image: {path}")

        indices = set()
        for frame in frames:
            index = frame["index"]
            identifier = frame["annotation_id"]

            if type(index) is not int or index < 1 or index in indices:
                raise ValueError(f"Invalid or duplicate keyframe index: {path}")
            if not isinstance(identifier, str) or not identifier:
                raise ValueError(f"Invalid annotation identifier: {path}")
            if identifier in expected:
                raise ValueError(f"Duplicate metadata identifier {identifier}: {path}")

            # Only geometry recovered from a live annotation is authoritative.
            frame.pop("edited_footprint", None)
            indices.add(index)
            expected[identifier] = frame

        # Keyframe order follows the stored indices, never PDF annotation order.
        geometry["key_frames"] = sorted(frames, key=lambda frame: frame["index"])

    return expected


def _expected_stroke_colors(metadata: dict, path: Path) -> dict:
    """Map registered keyframes to RGB colors, including older v2 PDFs."""
    colors = {}
    if metadata["version"] != 2:
        # Legacy static PDFs retain their identifier-only reader contract.
        return colors

    for image_index, geometry in enumerate(metadata["footprints"]):
        frames = geometry["key_frames"]
        count = len(frames)
        contiguous = [frame["index"] for frame in frames] == list(
            range(1, count + 1)
        )

        for frame in frames:
            identifier = frame["annotation_id"]
            if "stroke_color" in frame:
                color = _rgb_color(frame["stroke_color"])
                if color is None:
                    raise ValueError(
                        f"Invalid registered stroke color for {identifier}: {path}"
                    )
            elif contiguous:
                # PDFs generated before stroke_color was recorded used this
                # same deterministic palette and contiguous frame indices.
                color = key_frame_color(image_index, frame["index"] - 1, count)
            else:
                # Cannot safely reconstruct an older incomplete palette.
                continue

            colors[identifier] = color

    return colors


def _identify_annotations(
    page,
    metadata: dict,
    expected: dict,
    path: Path,
) -> dict:
    """Match explicit IDs first, then recover missing IDs by unique RGB."""
    colors = _expected_stroke_colors(metadata, path)
    annotations = {}
    anonymous = []

    for annotation in page.annots() or ():
        info = annotation.info
        values = (info.get("subject"), info.get("content"))
        identifiers = {value for value in values if value in expected}

        if len(identifiers) > 1:
            raise ValueError(f"Conflicting annotation identifiers: {path}")

        if identifiers:
            identifier = identifiers.pop()
            if (
                identifier in annotations
                or annotation.type[0] != pymupdf.PDF_ANNOT_SQUARE
            ):
                raise ValueError(
                    f"Invalid or duplicate annotation {identifier}: {path}"
                )
            annotations[identifier] = annotation.xref
            continue

        unregistered = next(
            (value for value in values
             if isinstance(value, str) and value.startswith("footprint-")),
            None,
        )
        if unregistered is not None:
            # An explicitly unregistered ID is not a lost identifier.
            print(f"WARNING: Unregistered footprint {unregistered}: {path}")
            continue

        if annotation.type[0] == pymupdf.PDF_ANNOT_SQUARE:
            anonymous.append((
                annotation.xref,
                _rgb_color(annotation.colors.get("stroke")),
            ))

    # Identified rectangles have priority regardless of PDF stacking order.
    # Only a missing identifier with a unique registered color is recoverable.
    if metadata["version"] == 2:
        unmatched = []
        for xref, color in anonymous:
            candidates = [
                identifier for identifier, expected_color in colors.items()
                if color is not None and _colors_match(color, expected_color)
            ]

            if not candidates:
                unmatched.append(xref)
                continue

            if len(candidates) != 1 or candidates[0] in annotations:
                raise ValueError(
                    f"Ambiguous footprint identity for annotation {xref}, "
                    f"stroke color {color}, candidates {candidates}: {path}"
                )

            identifier = candidates[0]
            annotations[identifier] = xref
            print(
                f"WARNING: Recovered missing identifier {identifier} "
                f"by stroke color: {path}"
            )

        # Distinguish a truly deleted footprint (no remaining rectangle)
        # from an unknown rectangle that might have lost both identity fields
        # and its original color. Never guess which missing keyframe it is.
        missing = sorted(set(expected) - set(annotations))
        if missing and unmatched:
            raise ValueError(
                f"Cannot identify rectangle annotations {unmatched}; "
                f"missing footprints {', '.join(missing)}: {path}"
            )

    return annotations


def read_footprint_pdf(path: Path) -> dict:
    """Read the edited rectangles of all available keyframes without writing."""
    path = Path(path)
    payload = path.read_bytes()

    with pymupdf.open(stream=payload, filetype="pdf") as doc:
        if len(doc) != 1:
            raise ValueError(f"Expected one page: {path}")

        metadata = json.loads(doc.embfile_get(METADATA_NAME))
        expected = _normalize_key_frames(metadata, path)
        transform = metadata["composition_to_pdf"]
        scale = transform["scale"]
        tx = transform["translate_x"]
        ty = transform["translate_y"]
        if not all(math.isfinite(v) for v in (scale, tx, ty)) or scale <= 0:
            raise ValueError(f"Invalid PDF transform: {path}")

        page = doc[0]
        annotations = _identify_annotations(page, metadata, expected, path)

    # Read the visible centerline independently for each registered keyframe.
    # The PDFs remain untouched; coincident outlines are not ambiguous.
    for identifier, xref in annotations.items():
        rect = _read_annotation_centerline(payload, xref, identifier, path)
        expected[identifier]["edited_footprint"] = {
            "x": (rect.x0 - tx) / scale,
            "y": (rect.y0 - ty) / scale,
            "width": rect.width / scale,
            "height": rect.height / scale,
        }

    for geometry in metadata["footprints"]:
        frames = geometry["key_frames"]
        missing = [f["annotation_id"] for f in frames if "edited_footprint" not in f]
        available = [f for f in frames if "edited_footprint" in f]

        if not available:
            raise ValueError(
                f"No readable keyframes for {geometry['original_image_path']}: {path}"
            )

        if missing:
            # The edited PDF is authoritative, not the original manifest.
            # Report deleted rectangles explicitly; do not regenerate them.
            print(
                f"WARNING: Missing keyframes {', '.join(missing)} "
                f"for {geometry['original_image_path']}: {path}"
            )

        geometry["key_frames"] = available

        # Preserve the original single-footprint reader contract for v1 PDFs.
        if metadata["version"] == 1:
            geometry["edited_footprint"] = dict(available[0]["edited_footprint"])

    return metadata
