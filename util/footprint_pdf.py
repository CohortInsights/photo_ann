import json
import math
from io import BytesIO
from pathlib import Path

import numpy as np
import pymupdf
from PIL import Image, ImageOps

MAX_PREVIEW_DIMENSION = 2000
MAX_PAGE_DIMENSION = 1000.0
LINE_WIDTH = 4.0
PAGE_MARGIN = 24.0
METADATA_NAME = "footprints.json"
COLORS = (
    (1, 1, 0), (0, 1, 1), (1, 0.4, 0.7),
    (0.4, 1, 0.3), (1, 0.5, 0), (0.7, 0.6, 1),
)


def composition_bounds(frame: dict, footprints: list[dict]) -> tuple:
    extents = [g["source_extent"] for g in footprints]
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
    metadata = {"version": 1, "frame": frame, "template": assignment["template"],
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
        for index, geometry in enumerate(footprints):
            photo = photos[geometry["photo_index"]]
            source_path = str(photo["source"]["original_image_path"])
            identifier = f"footprint-{index:03d}"
            rect = pdf_rect(geometry["cell"], transform)
            annotation = page.add_rect_annot(rect)
            annotation.set_colors(stroke=COLORS[index % len(COLORS)])
            annotation.set_border(width=LINE_WIDTH)
            annotation.set_info(title=Path(source_path).name, content=identifier,
                                subject=identifier)
            annotation.update()
            metadata["footprints"].append({**geometry, "annotation_id": identifier,
                                           "original_image_path": source_path})
        doc.embfile_add(METADATA_NAME, json.dumps(metadata, indent=2).encode("utf-8"),
                        filename=METADATA_NAME, desc="photo_ann footprint geometry")
        doc.set_metadata({"title": path.stem, "subject": "photo_ann footprint editor"})
        doc.xref_set_key(doc.pdf_catalog(), "OpenAction", "[" + str(page.xref) + " 0 R /Fit]")
        # Exclusive creation prevents accidental replacement of edited PDFs.
        payload = doc.tobytes(garbage=4, deflate=True)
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
            # Stable across changes in composition traversal order.
            import hashlib
            source_names = sorted(str(photos[i]["source"]["original_image_path"])
                                  for i in assignment["photos"])
            digest = hashlib.sha256(json.dumps(source_names).encode()).hexdigest()[:16]
            stem = Path(source_names[0]).stem
            path = output_directory / f"{stem}_{digest}.pdf"
            if write_footprint_pdf(path, photos, frame, assignment):
                created += 1
            else:
                skipped += 1
            paths.append(str(path))
    fpack["pdf_files"] = paths
    print(f"\nFootprint PDFs: {created} created, {skipped} preserved")
    print(f"  Directory: {output_directory}")



def _same_color(first, second) -> bool:
    return (first is not None and second is not None
            and len(first) == len(second) == 3
            and all(abs(a - b) <= 1e-4 for a, b in zip(first, second)))


def read_footprint_pdf(path: Path) -> dict:
    """Read visible footprint centerlines without modifying the PDF on disk."""
    path = Path(path)
    with pymupdf.open(path) as doc:
        if len(doc) != 1:
            raise ValueError(f"Expected one page: {path}")
        metadata = json.loads(doc.embfile_get(METADATA_NAME))
        if metadata.get("version") != 1:
            raise ValueError(f"Unsupported footprint version: {path}")
        transform = metadata["composition_to_pdf"]
        scale = transform["scale"]
        tx = transform["translate_x"]
        ty = transform["translate_y"]
        if not all(math.isfinite(v) for v in (scale, tx, ty)) or scale <= 0:
            raise ValueError(f"Invalid PDF transform: {path}")
        records = metadata["footprints"]
        expected = {geometry["annotation_id"] for geometry in records}
        if len(expected) != len(records):
            raise ValueError(f"Duplicate metadata identifiers: {path}")
        page = doc[0]
        annotations = {}
        for annotation in page.annots() or ():
            info = annotation.info
            identifier = info.get("subject")
            if identifier not in expected:
                identifier = info.get("content")
            if identifier not in expected:
                continue
            if identifier in annotations or annotation.type[0] != pymupdf.PDF_ANNOT_SQUARE:
                raise ValueError(f"Invalid or duplicate annotation {identifier}: {path}")
            annotations[identifier] = (annotation.colors.get("stroke"),
                                       pymupdf.Rect(annotation.rect))
        if expected != annotations.keys():
            raise ValueError(f"Missing annotations {expected - annotations.keys()}: {path}")

        # Bake only in memory. Match visible paths to the identified annotations.
        # Color and enclosing rectangle are used for path association, not identity.
        doc.bake(annots=True, widgets=False)
        drawings = []
        for drawing in doc.reload_page(page).get_drawings():
            items = drawing["items"]
            if len(items) == 1 and items[0][0] == "re":
                drawings.append((drawing.get("color"), items[0][1]))
        used = set()
        for geometry in records:
            identifier = geometry["annotation_id"]
            color, bounds = annotations[identifier]
            # Small tolerance for PDF floating-point coordinate conversion only.
            bounds = pymupdf.Rect(bounds.x0 - 0.01, bounds.y0 - 0.01,
                                  bounds.x1 + 0.01, bounds.y1 + 0.01)
            matches = [(i, rect) for i, (stroke, rect) in enumerate(drawings)
                       if _same_color(color, stroke) and bounds.contains(rect)
                       and not rect.is_empty]
            if len(matches) != 1 or matches[0][0] in used:
                raise ValueError(f"Missing or ambiguous centerline for {identifier}: {path}")
            index, rect = matches[0]
            used.add(index)
            geometry["edited_footprint"] = {
                "x": (rect.x0 - tx) / scale,
                "y": (rect.y0 - ty) / scale,
                "width": rect.width / scale,
                "height": rect.height / scale,
            }
        return metadata
