from io import BytesIO
from pathlib import Path
from datetime import datetime

from PIL import (
    Image,
    ImageOps,
)

def get_photo_dimensions(
    context: dict,
    photo: dict,
    original: bool = False,
) -> tuple[int, int]:
    """
    Return the visually oriented dimensions of
    the current or original source image.

    Obtain dimensions without decoding pixel
    data or creating a Pillow image copy.

    If original is True, obtain dimensions
    from the immutable original source file.

    Otherwise, respect the current in-memory
    image state, including byte-level changes.
    """

    def oriented_dimensions(
        image: Image.Image,
    ) -> tuple[int, int]:

        width, height = image.size

        orientation = image.getexif().get(
            274,
            1,
        )

        if orientation in (5, 6, 7, 8):
            return height, width

        return width, height

    if original:
        source_path = photo["source"].get(
            "original_image_path"
        )

        if source_path is None:
            raise ValueError(
                "Photo does not contain "
                "original_image_path"
            )

        with Image.open(source_path) as image:
            return oriented_dimensions(image)

    current_image = photo.get("image")

    if isinstance(
        current_image,
        Image.Image,
    ):
        return current_image.size

    image_path = photo["source"]["image_path"]

    cache = context.get(
        "image_cache",
        {},
    )

    data = cache.get(image_path)

    if data is not None:
        position = data.tell()

        try:
            data.seek(0)

            with Image.open(data) as image:
                return oriented_dimensions(image)

        finally:
            data.seek(position)

    with Image.open(image_path) as image:
        return oriented_dimensions(image)

def get_image(
    context: dict,
    photo: dict
) -> BytesIO:
    """
    Return the current image as an in-memory JPEG byte stream.

    The source image is loaded from disk only on first access.

    If the current image state is a Pillow Image, JPEG bytes are
    materialized on demand and cached.

    No data is written to disk by this function.
    """
    processed_image = photo.get(
        "image"
    )

    image_path = photo["source"]["image_path"]

    cache = context.setdefault(
        "image_cache",
        {}
    )

    if isinstance(
        processed_image,
        Image.Image
    ):
        output = BytesIO()

        processed_image.save(
            output,
            format="JPEG",
            quality=photo.get(
                "_image_quality",
                95,
            ),
        )

        output.seek(0)

        cache[image_path] = output

        return output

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
    Replace the current image with JPEG byte data.

    Any cached Pillow representation is invalidated because
    the byte representation is now the current image state.

    Nothing is written to disk.
    """
    #
    # A byte-level transformation supersedes any
    # Pillow representation of the image.
    #
    photo.pop(
        "image",
        None,
    )

    photo.pop(
        "_image_quality",
        None,
    )

    image_path = photo["source"]["image_path"]

    cache = context.setdefault(
        "image_cache",
        {}
    )

    image = cache.get(
        image_path
    )

    if image is None:
        image = BytesIO()
        cache[image_path] = image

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


def get_pillow_image(
    context: dict,
    photo: dict,
    include_source: bool = False,
) -> Image.Image | tuple[
    Image.Image,
    Image.Image,
]:
    """
    Return the current photo as a visually
    oriented Pillow image.

    If include_source is True, also return
    the immutable original source image as:

        (current_image, source_image)
    """

    current_image = photo.get(
        "image"
    )

    if isinstance(
        current_image,
        Image.Image,
    ):
        image = current_image.copy()

    else:
        data = get_image(
            context,
            photo,
        )

        data.seek(0)

        with Image.open(data) as source:
            image = ImageOps.exif_transpose(
                source
            )

            if image.mode != "RGB":
                image = image.convert(
                    "RGB"
                )

            image = image.copy()

        data.seek(0)

    if not include_source:
        return image

    source_path = photo[
        "source"
    ].get(
        "original_image_path"
    )

    if source_path is None:
        raise ValueError(
            "Photo does not contain "
            "original_image_path"
        )

    with Image.open(
        source_path
    ) as source:
        source_image = (
            ImageOps.exif_transpose(
                source
            )
        )

        if source_image.mode != "RGB":
            source_image = (
                source_image.convert(
                    "RGB"
                )
            )

        source_image = (
            source_image.copy()
        )

    return (
        image,
        source_image,
    )

def set_pillow_image(
    context: dict,
    photo: dict,
    image: Image.Image,
    quality: int = 95
) -> None:
    """
    Replace the current image state with a Pillow Image.

    The image remains uncompressed in memory. JPEG encoding is
    deferred until JPEG byte access or final image export is
    actually required.

    Nothing is written to disk.
    """
    photo["image"] = (
        image.convert("RGB")
        if image.mode != "RGB"
        else image.copy()
    )

    #
    # Preserve the requested JPEG quality in case the
    # image later needs to be materialized as JPEG bytes.
    #
    photo["_image_quality"] = quality


def write_image(
    context: dict,
    photo: dict,
    output_path: Path,
    exif: Image.Exif | None = None,
    quality: int = 95
) -> None:
    """
    Write the current image to disk.

    If a render_callback is registered, render the image
    on demand and write it directly without caching it.

    Otherwise, preserve the existing image-writing behavior.
    """
    callback = photo.get("render_callback")

    if callback is not None:
        with callback() as image:
            save_options = {
                "format": "JPEG",
                "quality": quality,
            }

            if exif is not None:
                save_options["exif"] = exif

            image.save(
                output_path,
                **save_options,
            )

        return

    if exif is not None:
        image = get_pillow_image(
            context,
            photo
        )

        image.save(
            output_path,
            format="JPEG",
            quality=quality,
            exif=exif
        )

        return

    image_data = get_image(
        context,
        photo
    )

    output_path.write_bytes(
        image_data.getvalue()
    )