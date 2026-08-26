from PIL import Image


def fill_image(
    image: Image.Image,
    width: int,
    height: int,
) -> Image.Image:
    """
    Scale and crop an image so that it exactly fills
    the requested dimensions.

    Scaling is uniform and preserves aspect ratio.

    The image is scaled sufficiently to cover the
    entire target rectangle. Any excess area is then
    removed using a balanced center crop.

    Both downscaling and enlargement are permitted.
    """

    if width <= 0 or height <= 0:
        raise ValueError(
            f"Invalid fill dimensions: "
            f"{width}x{height}"
        )

    source_width = image.width
    source_height = image.height

    if source_width <= 0 or source_height <= 0:
        raise ValueError(
            f"Invalid source dimensions: "
            f"{source_width}x{source_height}"
        )

    scale = max(
        width / source_width,
        height / source_height,
    )

    scaled_width = max(
        width,
        round(
            source_width * scale
        ),
    )

    scaled_height = max(
        height,
        round(
            source_height * scale
        ),
    )

    resized = image.resize(
        (
            scaled_width,
            scaled_height,
        ),
        Image.Resampling.LANCZOS,
    )

    left = (
        scaled_width - width
    ) // 2

    top = (
        scaled_height - height
    ) // 2

    right = left + width
    bottom = top + height

    return resized.crop(
        (
            left,
            top,
            right,
            bottom,
        )
    )