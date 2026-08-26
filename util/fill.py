from PIL import (
    Image,
    ImageFilter,
    ImageOps,
)

from util.blur import blur_vertical_seam, blur_horizontal_seam

DEFAULT_FILL = {
    "border": "balanced",
    "method": "mirror-image",
    "blur_width": 20,
    "mirror_max_fraction": 0.05,
    "static_fill_color": "black",
}


def _blur_radius(
    image: Image.Image,
) -> int:
    return max(
        2,
        round(
            min(
                image.width,
                image.height,
            )
            * 0.02
        ),
    )


def _blur(
    image: Image.Image,
    enabled: bool,
) -> Image.Image:
    if not enabled:
        return image

    return image.filter(
        ImageFilter.GaussianBlur(
            radius=_blur_radius(
                image
            )
        )
    )




def _extend_horizontal(
    image: Image.Image,
    left: int,
    right: int,
    blur_width: int,
    use_mirror: bool,
    static_fill_color: str,
) -> Image.Image:
    width = image.width
    height = image.height

    result = Image.new(
        "RGB",
        (
            left + width + right,
            height,
        ),
        static_fill_color,
    )

    result.paste(
        image,
        (
            left,
            0,
        ),
    )

    #
    # Fill left border.
    #
    if left > 0 and use_mirror:
        segment = image.crop(
            (
                0,
                0,
                min(left, width),
                height,
            )
        )

        extension = ImageOps.mirror(
            segment
        )

        result.paste(
            extension,
            (
                left - extension.width,
                0,
            ),
        )

    #
    # Fill right border.
    #
    if right > 0 and use_mirror:
        segment = image.crop(
            (
                max(0, width - right),
                0,
                width,
                height,
            )
        )

        extension = ImageOps.mirror(
            segment
        )

        result.paste(
            extension,
            (
                left + width,
                0,
            ),
        )

    #
    # Blur only a fixed-width transition
    # across each fill/source seam.
    #
    if left > 0:
        blur_vertical_seam(
            result,
            left,
            blur_width,
        )

    if right > 0:
        blur_vertical_seam(
            result,
            left + width,
            blur_width,
        )
    return result

def _extend_vertical(
    image: Image.Image,
    top: int,
    bottom: int,
    blur_width: int,
    use_mirror: bool,
    static_fill_color: str,
) -> Image.Image:
    width = image.width
    height = image.height

    result = Image.new(
        "RGB",
        (
            width,
            top + height + bottom,
        ),
        static_fill_color,
    )

    result.paste(
        image,
        (
            0,
            top,
        ),
    )

    if top > 0 and use_mirror:
        segment = image.crop(
            (
                0,
                0,
                width,
                min(top, height),
            )
        )

        extension = ImageOps.flip(
            segment
        )

        result.paste(
            extension,
            (
                0,
                top - extension.height,
            ),
        )

    if bottom > 0 and use_mirror:
        segment = image.crop(
            (
                0,
                max(0, height - bottom),
                width,
                height,
            )
        )

        extension = ImageOps.flip(
            segment
        )

        result.paste(
            extension,
            (
                0,
                top + height,
            ),
        )

    if top > 0:
        blur_horizontal_seam(
            result,
            top,
            blur_width,
        )

    if bottom > 0:
        blur_horizontal_seam(
            result,
            top + height,
            blur_width,
        )
    return result


def fill_image(
    image: Image.Image,
    width: int,
    height: int,
    config: dict | None = None,
) -> Image.Image:
    """
    Fill an image to the target aspect ratio
    without cropping or distortion.

    One fill strategy is selected for the entire
    photo/cell operation:

        mirror:
            original edge segment s
            + mirrored segment s
            + blur entire 2s region

        static:
            original edge segment s
            + static-color segment s
            + blur entire 2s region

    Mirror and static fill are never mixed within
    a single photo.
    """
    if width <= 0 or height <= 0:
        raise ValueError(
            f"Invalid fill dimensions: "
            f"{width}x{height}"
        )

    source = image.convert(
        "RGB"
    )

    source_width = source.width
    source_height = source.height

    if source_width <= 0 or source_height <= 0:
        raise ValueError(
            f"Invalid source dimensions: "
            f"{source_width}x{source_height}"
        )

    fill = {
        **DEFAULT_FILL,
        **(config or {}),
    }

    if fill["border"] != "balanced":
        raise ValueError(
            "fill.border currently supports "
            "only 'balanced'"
        )

    if fill["method"] != "mirror-image":
        raise ValueError(
            "fill.method currently supports "
            "only 'mirror-image'"
        )

    mirror_max_fraction = fill[
        "mirror_max_fraction"
    ]

    if not isinstance(
        mirror_max_fraction,
        (int, float),
    ):
        raise ValueError(
            "fill.mirror_max_fraction "
            "must be numeric"
        )

    if not 0 <= mirror_max_fraction <= 1:
        raise ValueError(
            "fill.mirror_max_fraction must "
            "be between 0 and 1"
        )

    static_fill_color = fill[
        "static_fill_color"
    ]

    blur_width = fill["blur_width"]

    source_ar = (
        source_width
        / source_height
    )

    target_ar = (
        width
        / height
    )

    if source_ar < target_ar:
        expanded_width = round(
            source_height
            * target_ar
        )

        added = (
            expanded_width
            - source_width
        )

        left = added // 2
        right = added - left

        s = max(
            left,
            right,
        )

        use_mirror = (
            s
            <= source_width
            * mirror_max_fraction
        )

        expanded = _extend_horizontal(
            source,
            left,
            right,
            blur_width,
            use_mirror,
            static_fill_color,
        )

    elif source_ar > target_ar:
        expanded_height = round(
            source_width
            / target_ar
        )

        added = (
            expanded_height
            - source_height
        )

        top = added // 2
        bottom = added - top

        s = max(
            top,
            bottom,
        )

        use_mirror = (
            s
            <= source_height
            * mirror_max_fraction
        )

        expanded = _extend_vertical(
            source,
            top,
            bottom,
            blur_width,
            use_mirror,
            static_fill_color,
        )

    else:
        expanded = source.copy()

    return expanded.resize(
        (
            width,
            height,
        ),
        Image.Resampling.LANCZOS,
    )