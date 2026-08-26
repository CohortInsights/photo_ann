from io import BytesIO
from pathlib import Path
from datetime import datetime

from PIL import Image


def get_photo_dimensions(
    context: dict,
    photo: dict
) -> tuple[int, int]:
    """
    Return the dimensions of the current
    in-memory image for a photo.
    """
    processed_image = photo.get(
        "image"
    )

    if isinstance(
        processed_image,
        Image.Image
    ):
        return (
            processed_image.width,
            processed_image.height
        )

    image_data = get_image(
        context,
        photo
    )

    with Image.open(
        image_data
    ) as image:
        dimensions = (
            image.width,
            image.height
        )

    image_data.seek(0)

    return dimensions

def get_image(context: dict, photo: dict) -> BytesIO:
    """
    Return the current in-memory image for a photo.

    The source image is loaded from disk only on first access.
    Subsequent callers receive the same cached BytesIO object.

    Pipeline modules may modify the cached object in memory.
    No data is written to disk by this function.
    """
    image_path = photo["source"]["image_path"]

    cache = context.setdefault(
        "image_cache",
        {}
    )

    if image_path not in cache:
        cache[image_path] = BytesIO(
            Path(image_path).read_bytes()
        )

    image = cache[image_path]
    image.seek(0)

    return image

def set_image(
    context: dict,
    photo: dict,
    data: bytes
) -> BytesIO:
    """
    Replace the current cached image contents.

    The existing BytesIO object is reused.
    Nothing is written to disk.
    """
    image = get_image(
        context,
        photo
    )

    image.seek(0)
    image.truncate(0)
    image.write(data)
    image.seek(0)

    return image

def get_photo_datetime(
    photo: dict
) -> datetime:
    """
    Return canonical taken_time as a datetime
    for deterministic chronological sorting.
    """
    value = (
        photo[
            "metadata"
        ][
            "canonical"
        ][
            "photo"
        ][
            "taken_time"
        ]
    )

    if isinstance(
        value,
        datetime
    ):
        return value

    if isinstance(
        value,
        (int, float)
    ):
        return datetime.fromtimestamp(
            value
        )

    if isinstance(
        value,
        str
    ):
        value = value.strip()

        if value.isdigit():
            return datetime.fromtimestamp(
                int(value)
            )

        if value.endswith("Z"):
            value = (
                value[:-1]
                + "+00:00"
            )

        return datetime.fromisoformat(
            value
        )

    raise ValueError(
        "Unsupported photo.taken_time "
        f"value: {value!r}"
    )