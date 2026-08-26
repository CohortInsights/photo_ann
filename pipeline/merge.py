from copy import deepcopy
from io import BytesIO

from PIL import Image

from util.image import (
    get_image,
    set_image,
)


def process(
    context: dict,
    config: dict
) -> None:
    """
    Merge strongly portrait-oriented photos into
    landscape composites.

    Portrait candidates are paired in their existing
    order. Each pair is resized to the larger image
    height while preserving aspect ratio, then
    stitched side-by-side.

    If there is an odd number of portrait candidates,
    the final unmatched portrait is left unchanged.

    All processing is performed in memory.
    """
    photos = context.get(
        "photos",
        []
    )

    max_aspect_ratio = float(
        config.get(
            "max_aspect_ratio",
            0.80
        )
    )

    candidates = []

    for index, photo in enumerate(
        photos
    ):
        image_data = get_image(
            context,
            photo
        )

        with Image.open(
            image_data
        ) as image:
            width = image.width
            height = image.height

        image_data.seek(0)

        aspect_ratio = (
            width
            / height
        )

        photo.setdefault(
            "processing",
            {}
        )

        if (
            aspect_ratio
            <= max_aspect_ratio
        ):
            candidates.append(
                index
            )

            photo[
                "processing"
            ][
                "merge_portrait"
            ] = {
                "status": "candidate",
                "aspect_ratio": aspect_ratio,
            }

        else:
            photo[
                "processing"
            ][
                "merge_portrait"
            ] = {
                "status": "not_candidate",
                "aspect_ratio": aspect_ratio,
            }

    replacements = {}
    removed = set()

    for i in range(
        0,
        len(candidates) - 1,
        2
    ):
        left_index = (
            candidates[i]
        )

        right_index = (
            candidates[i + 1]
        )

        merged_photo = merge_pair(
            context,
            photos[left_index],
            photos[right_index]
        )

        replacements[
            left_index
        ] = merged_photo

        removed.add(
            right_index
        )

    if len(candidates) % 2:
        unmatched_index = (
            candidates[-1]
        )

        unmatched_photo = (
            photos[
                unmatched_index
            ]
        )

        image_data = get_image(
            context,
            unmatched_photo
        )

        with Image.open(
            image_data
        ) as image:
            aspect_ratio = (
                image.width
                / image.height
            )

        image_data.seek(0)

        unmatched_photo[
            "processing"
        ][
            "merge_portrait"
        ] = {
            "status": "unmatched",
            "aspect_ratio": aspect_ratio,
        }

    merged_photos = []

    for index, photo in enumerate(
        photos
    ):
        if index in removed:
            continue

        if index in replacements:
            merged_photos.append(
                replacements[
                    index
                ]
            )

        else:
            merged_photos.append(
                photo
            )

    context[
        "photos"
    ] = merged_photos


def merge_pair(
    context: dict,
    left_photo: dict,
    right_photo: dict
) -> dict:
    """
    Merge two photos horizontally.

    The smaller image is upsampled to the height
    of the larger image.
    """
    left_data = get_image(
        context,
        left_photo
    )

    right_data = get_image(
        context,
        right_photo
    )

    with Image.open(
        left_data
    ) as image:
        left_image = image.convert(
            "RGB"
        ).copy()

    with Image.open(
        right_data
    ) as image:
        right_image = image.convert(
            "RGB"
        ).copy()

    left_data.seek(0)
    right_data.seek(0)

    target_height = max(
        left_image.height,
        right_image.height
    )

    left_image = resize_to_height(
        left_image,
        target_height
    )

    right_image = resize_to_height(
        right_image,
        target_height
    )

    merged_width = (
        left_image.width
        + right_image.width
    )

    merged_image = Image.new(
        "RGB",
        (
            merged_width,
            target_height
        )
    )

    merged_image.paste(
        left_image,
        (0, 0)
    )

    merged_image.paste(
        right_image,
        (
            left_image.width,
            0
        )
    )

    merged_photo = deepcopy(
        left_photo
    )

    output = BytesIO()

    merged_image.save(
        output,
        format="JPEG",
        quality=95
    )

    set_image(
        context,
        merged_photo,
        output.getvalue()
    )

    merged_photo.setdefault(
        "processing",
        {}
    )

    merged_photo[
        "processing"
    ][
        "merge_portrait"
    ] = {
        "status": "merged",
        "source_count": 2,
        "width": merged_width,
        "height": target_height,
        "aspect_ratio": (
            merged_width
            / target_height
        ),
    }

    return merged_photo


def resize_to_height(
    image: Image.Image,
    target_height: int
) -> Image.Image:
    """
    Resize an image to the requested height while
    preserving aspect ratio.
    """
    if (
        image.height
        == target_height
    ):
        return image

    scale = (
        target_height
        / image.height
    )

    target_width = round(
        image.width
        * scale
    )

    return image.resize(
        (
            target_width,
            target_height
        ),
        Image.Resampling.LANCZOS
    )