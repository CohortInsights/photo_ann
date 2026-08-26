import numpy as np

from PIL import Image


def _smooth(
    values: np.ndarray,
    axis: int,
    passes: int,
) -> np.ndarray:
    result = values.astype(
        np.float32
    )

    for _ in range(passes):
        previous = result.copy()

        center = [slice(None)] * 3
        before = [slice(None)] * 3
        after = [slice(None)] * 3

        center[axis] = slice(1, -1)
        before[axis] = slice(0, -2)
        after[axis] = slice(2, None)

        result[tuple(center)] = (
            0.25 * previous[tuple(before)]
            + 0.50 * previous[tuple(center)]
            + 0.25 * previous[tuple(after)]
        )

    return np.clip(
        result,
        0,
        255,
    ).astype(
        np.uint8
    )


def _smooth_seam(
    image: Image.Image,
    seam: int,
    width: int,
    axis: int,
) -> None:
    if width <= 0:
        return

    dimension = image.size[axis]

    width = min(
        width,
        seam,
        dimension - seam,
    )

    if width <= 0:
        return

    start = seam - width
    end = seam + width + 1

    box = (
        (start, 0, end, image.height)
        if axis == 0
        else (0, start, image.width, end)
    )

    strip = image.crop(
        box
    ).convert(
        "RGB"
    )

    pixels = np.asarray(
        strip
    )

    smoothed = _smooth(
        pixels,
        axis=1 if axis == 0 else 0,
        passes=width,
    )

    image.paste(
        Image.fromarray(
            smoothed
        ),
        (
            start,
            0,
        )
        if axis == 0
        else (
            0,
            start,
        ),
    )


def blur_vertical_seam(
    image: Image.Image,
    seam_x: int,
    blur_width: int,
) -> None:
    _smooth_seam(
        image,
        seam_x,
        blur_width,
        axis=0,
    )


def blur_horizontal_seam(
    image: Image.Image,
    seam_y: int,
    blur_width: int,
) -> None:
    _smooth_seam(
        image,
        seam_y,
        blur_width,
        axis=1,
    )