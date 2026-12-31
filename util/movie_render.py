"""Prepare stable source canvases and render a fixed-layout animated composition."""
from bisect import bisect_right
from contextlib import ExitStack
from dataclasses import dataclass
import math

import numpy as np
from PIL import Image, ImageColor, ImageOps

from util.fill import _extend_horizontal, _extend_vertical
from util.footprint_render import draw_internal_borders


@dataclass
class PreparedCell:
    image: Image.Image
    destination: tuple[int, int, int, int]
    key_frames: list[tuple[float, float, float, float]]
    knots: list[float]
    origin_x: int
    origin_y: int


def interval_knots(count: int, weights, name: str) -> list[float]:
    """Normalize positive relative interval weights to a unit clip timeline."""
    if count < 1:
        raise ValueError(f"No keyframes: {name}")
    if count == 1:
        return [0.0]

    intervals = count - 1
    if weights is None:
        weights = [1.0] * intervals
    valid = (
        isinstance(weights, (list, tuple))
        and len(weights) == intervals
        and all(isinstance(w, (int, float)) and not isinstance(w, bool)
                and math.isfinite(w) and w > 0 for w in weights)
    )
    if not valid:
        print(
            f"WARNING: Invalid interval_weights for {name}; "
            f"using {intervals} equal interval(s)"
        )
        weights = [1.0] * intervals

    # Normalize by the largest weight first to avoid overflow.
    maximum = max(weights)
    weights = [w / maximum for w in weights]
    total = sum(weights)
    knots = [0.0]
    for weight in weights:
        knots.append(knots[-1] + weight / total)
    knots[-1] = 1.0
    # Extreme disparities can collapse intervals at floating-point precision.
    if any(b <= a for a, b in zip(knots, knots[1:])):
        print(f"WARNING: Unrepresentable interval weights for {name}; using equal spacing")
        return [i / intervals for i in range(intervals + 1)]
    return knots


def interpolate_rectangle(
    rectangles: list[tuple], knots: list[float],
    progress: float, interpolation: str,
) -> tuple[float, float, float, float]:
    """Interpolate centers and sizes, including the exact endpoint rectangles."""
    if interpolation not in ("linear", "smoothstep"):
        raise ValueError(f"Unsupported movie interpolation: {interpolation}")
    if len(rectangles) == 1 or progress <= 0:
        return rectangles[0]
    if progress >= 1:
        return rectangles[-1]

    i = min(bisect_right(knots, progress) - 1, len(rectangles) - 2)
    u = (progress - knots[i]) / (knots[i + 1] - knots[i])
    if interpolation == "smoothstep":
        u = u * u * (3.0 - 2.0 * u)

    x0, y0, w0, h0 = rectangles[i]
    x1, y1, w1, h1 = rectangles[i + 1]
    cx = (1 - u) * (x0 + w0 / 2) + u * (x1 + w1 / 2)
    cy = (1 - u) * (y0 + h0 / 2) + u * (y1 + h1 / 2)
    w = (1 - u) * w0 + u * w1
    h = (1 - u) * h0 + u * h1
    return (cx - w / 2, cy - h / 2, w, h)


def fit_key_frames(cell: dict, target_ar: float) -> list[tuple]:
    """Fit each source selection to its stationary destination without distortion."""
    frames = cell["key_frames"]
    name = cell["source_path"]
    if not frames:
        raise ValueError(f"No movie keyframes for {name}")

    tolerance = float(cell.get("geometry_tolerance", 0.0))
    if not math.isfinite(tolerance) or tolerance < 0:
        raise ValueError(f"Invalid keyframe geometry tolerance: {name}")

    result = []
    reference_ar = None
    for frame in frames:
        x, y, w, h = (float(frame[k]) for k in ("x", "y", "width", "height"))
        if not all(math.isfinite(v) for v in (x, y, w, h)) or w <= 0 or h <= 0:
            raise ValueError(f"Invalid keyframe rectangle for {name}")

        if reference_ar is None:
            reference_ar = w / h
        else:
            # Allow visible PDF stroke-centerline rounding, plus a small
            # relative geometric tolerance. Deliberate AR changes are rejected.
            error = abs(w - reference_ar * h)
            allowed = max(
                0.01 * max(w, reference_ar * h),
                2 * tolerance * (1 + reference_ar),
            )
            if error > allowed:
                raise ValueError(
                    f"Movie keyframes must have constant aspect ratio for {name}; "
                    f"found {w/h:.4f} and {reference_ar:.4f}"
                )

        # Preserve the complete selected rectangle. If its AR differs from
        # the target, extend it symmetrically along the deficient dimension.
        # Real surrounding source pixels are preferred; missing source pixels
        # are provided by the stable, extended canvas built below.
        fitted_w = max(w, h * target_ar)
        fitted_h = max(h, w / target_ar)
        result.append((
            x - (fitted_w - w) / 2,
            y - (fitted_h - h) / 2,
            fitted_w, fitted_h,
        ))

    return result


def extend_source(
    image: Image.Image,
    rectangles: list[tuple],
    fill: dict,
) -> tuple[Image.Image, int, int]:
    """Extend the source once to contain every frame of its fitted trajectory."""
    config = {
        "border": "balanced",
        "method": "mirror-image",
        "mirror_max_fraction": 0.05,
        "blur_width": 20,
        "static_fill_color": "black",
        **fill,
    }
    if config["border"] != "balanced" or config["method"] != "mirror-image":
        raise ValueError("Movie fill requires balanced, mirror-image fill configuration")
    fraction = config["mirror_max_fraction"]
    if not isinstance(fraction, (int, float)) or not 0 <= fraction <= 1:
        raise ValueError("fill.mirror_max_fraction must be between 0 and 1")
    blur_width = config["blur_width"]
    if type(blur_width) is not int or blur_width < 0:
        raise ValueError("fill.blur_width must be a nonnegative integer")

    source_w, source_h = image.size
    # The center and extent of every intermediate rectangle lie between the
    # corresponding endpoints (also for smoothstep). Endpoint bounds suffice.
    x_min = math.floor(min(x for x, _, _, _ in rectangles))
    y_min = math.floor(min(y for _, y, _, _ in rectangles))
    x_max = math.ceil(max(x + w for x, _, w, _ in rectangles))
    y_max = math.ceil(max(y + h for _, y, _, h in rectangles))

    # A two-pixel sampling margin where synthetic pixels are actually needed.
    left = -x_min + 2 if x_min < 0 else 0
    top = -y_min + 2 if y_min < 0 else 0
    right = x_max - source_w + 2 if x_max > source_w else 0
    bottom = y_max - source_h + 2 if y_max > source_h else 0

    if not any((left, top, right, bottom)):
        return image, 0, 0

    # Select one existing fill strategy for the entire trajectory, never
    # switching between mirror and static color as the footprint moves.
    use_mirror = (
        max(left, right) <= source_w * fraction
        and max(top, bottom) <= source_h * fraction
    )
    color = config["static_fill_color"]
    new = image
    try:
        if left or right:
            new = _extend_horizontal(
                image, left, right, blur_width, use_mirror, color
            )
        if top or bottom:
            vertical = _extend_vertical(
                new, top, bottom, blur_width, use_mirror, color
            )
            if new is not image:
                new.close()
            new = vertical
    except Exception:
        if new is not image:
            new.close()
        raise

    return new, -left, -top


def scaled_destination(cell: dict, frame: dict, width: int, height: int) -> tuple:
    d = cell["destination"]
    x, y, w, h = (d[k] for k in ("x", "y", "width", "height"))
    if not all(math.isfinite(v) for v in (x,y,w,h)) or w <= 0 or h <= 0:
        raise ValueError(f"Invalid destination: {cell['source_path']}")
    sx, sy = width / frame["width"], height / frame["height"]
    left, top = round(x * sx), round(y * sy)
    right, bottom = round((x + w) * sx), round((y + h) * sy)
    if not (0 <= left < right <= width and 0 <= top < bottom <= height):
        raise ValueError(f"Destination outside movie frame: {cell['source_path']}")
    return left, top, right, bottom


class PreparedComposition:
    """Own decoded pixels for one composition; release them on context exit."""

    def __init__(self, data: dict, width: int, height: int):
        self.data = data
        self.width, self.height = width, height
        self.cells: list[PreparedCell] = []
        self.resources = ExitStack()

    def __enter__(self):
        try:
            self._prepare()
        except Exception:
            self.resources.close()
            raise
        return self

    def __exit__(self, *exc):
        self.resources.close()

    def _prepare(self):
        frame = self.data["frame"]
        fw, fh = frame["width"], frame["height"]
        if fw <= 0 or fh <= 0 or fw * self.height != fh * self.width:
            raise ValueError(
                f"Movie frame {self.width}x{self.height} must match "
                f"composition aspect ratio {fw}x{fh}"
            )
        if not self.data["cells"]:
            raise ValueError("No cells in movie composition")

        self.background = ImageColor.getcolor(self.data.get("background", "black"), "RGB")
        self.counts = np.zeros((self.height, self.width), dtype=np.uint32)
        owners = np.zeros_like(self.counts)
        fill = self.data.get("fill", {})
        for i, cell in enumerate(self.data["cells"], start=1):
            # Decode just once; the preview PDF or a flattened static image
            # is never used as the photographic source for a movie.
            dest = scaled_destination(cell, frame, self.width, self.height)
            left, top, right, bottom = dest
            target_ar = (right - left) / (bottom - top)
            frames = fit_key_frames(cell, target_ar)
            knots = interval_knots(len(frames), cell.get("interval_weights"),
                                   cell["source_path"])

            with Image.open(cell["source_path"]) as original:
                image = ImageOps.exif_transpose(original).convert("RGB")
            self.resources.callback(image.close)
            expected = cell["source"]
            if image.size != (expected["width"], expected["height"]):
                raise ValueError(f"Source dimensions changed: {cell['source_path']}")

            canvas, ox, oy = extend_source(image, frames, fill)
            if canvas is not image:
                self.resources.callback(canvas.close)
                image.close()

            self.cells.append(PreparedCell(canvas, dest, frames, knots, ox, oy))
            self.counts[top:bottom, left:right] += 1
            owners[top:bottom, left:right] = i

        self.has_overlap = bool(np.any(self.counts > 1))
        self.covered = self.counts != 0
        border_width = self.data.get("border_width", 0)
        if type(border_width) is not int or border_width < 0:
            raise ValueError("border_width must be a nonnegative integer")

        # Shared border implementation; derive a stationary mask once.
        scaled_width = round(border_width * self.width / fw)
        self.border_mask = None
        if scaled_width > 0:
            marker = np.ones((self.height, self.width, 1), dtype=np.uint8)
            draw_internal_borders(marker, owners, self.counts, scaled_width)
            self.border_mask = marker[..., 0] == 0

    def render(self, progress: float, interpolation: str) -> np.ndarray:
        """Render one RGB movie frame at an interpolation progress in [0,1]."""
        if self.has_overlap:
            sums = np.zeros((self.height, self.width, 3), dtype=np.float32)
        else:
            pixels = np.empty((self.height, self.width, 3), dtype=np.uint8)
            pixels[:] = self.background

        for cell in self.cells:
            left, top, right, bottom = cell.destination
            w, h = right - left, bottom - top
            x, y, sw, sh = interpolate_rectangle(
                cell.key_frames, cell.knots, progress, interpolation
            )
            with cell.image.transform(
                (w, h), Image.Transform.AFFINE,
                (sw / w, 0, x - cell.origin_x,
                 0, sh / h, y - cell.origin_y),
                resample=Image.Resampling.BICUBIC,
            ) as tile:
                array = np.asarray(tile)
                if self.has_overlap:
                    sums[top:bottom, left:right] += array
                else:
                    pixels[top:bottom, left:right] = array

        if self.has_overlap:
            np.divide(sums, self.counts[..., None], out=sums,
                      where=self.covered[..., None])
            sums[~self.covered] = self.background
            pixels = np.rint(sums).clip(0, 255).astype(np.uint8)

        if self.border_mask is not None:
            pixels[self.border_mask] = 0
        return pixels
