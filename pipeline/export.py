from datetime import datetime
from pathlib import Path

from PIL import Image

from util.image import get_image


def report_summary(
    photos: list[dict],
    output_directory: Path
) -> None:
    exported = sum(
        1
        for photo in photos
        if photo.get("processing", {})
                .get("export", {})
                .get("status") == "exported"
    )

    print("\nExport summary:")
    print(f"  output directory: {output_directory}")
    print(f"  exported:         {exported}/{len(photos)}")


def parse_taken_time(
    value
) -> datetime:
    """
    Convert the canonical taken_time value
    into a datetime suitable for EXIF export.
    """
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


def build_exif(
    photo: dict
) -> Image.Exif:
    """
    Build EXIF metadata for the exported JPEG
    using canonical photo metadata.
    """
    canonical = (
        photo[
            "metadata"
        ][
            "canonical"
        ]
    )

    taken_time = (
        canonical[
            "photo"
        ][
            "taken_time"
        ]
    )

    taken_datetime = (
        parse_taken_time(
            taken_time
        )
    )

    exif_datetime = (
        taken_datetime.strftime(
            "%Y:%m:%d %H:%M:%S"
        )
    )

    exif = Image.Exif()

    #
    # EXIF timestamp fields:
    #
    # 306   DateTime
    # 36867 DateTimeOriginal
    # 36868 DateTimeDigitized
    #
    exif[306] = (
        exif_datetime
    )

    exif[36867] = (
        exif_datetime
    )

    exif[36868] = (
        exif_datetime
    )

    return exif


def process(
    context: dict,
    config: dict
) -> None:
    photos = context.get(
        "photos",
        []
    )

    output_directory = Path(
        config["output_directory"]
    )

    file_prefix = config.get(
        "file_prefix"
    )

    output_directory.mkdir(
        parents=True,
        exist_ok=True
    )

    #
    # Export photos chronologically according to the canonical
    # Google Photos taken time.
    #
    photos = sorted(
        photos,
        key=lambda photo: (
            photo["metadata"]
                 ["canonical"]
                 ["photo"]
                 ["taken_time"]
            or ""
        )
    )

    for index, photo in enumerate(
        photos,
        start=1
    ):
        source_path = Path(
            photo["source"]["image_path"]
        )

        if file_prefix:
            prefix = file_prefix.format(
                index=index
            )

            filename = (
                prefix
                + source_path.name
            )
        else:
            filename = (
                source_path.name
            )

        output_path = (
            output_directory
            / filename
        )

        #
        # If an earlier processing stage changed the pixels,
        # export that in-memory PIL image and restore the
        # canonical capture time into EXIF.
        #
        processed_image = photo.get(
            "image"
        )

        if processed_image is not None:
            exif = build_exif(
                photo
            )

            processed_image.save(
                output_path,
                format="JPEG",
                quality=95,
                exif=exif
            )

        else:
            #
            # Otherwise preserve the existing processed JPEG
            # byte stream without recompressing the image.
            #
            image = get_image(
                context,
                photo
            )

            image.seek(0)

            output_path.write_bytes(
                image.read()
            )

            image.seek(0)

        photo.setdefault(
            "processing",
            {}
        )

        photo[
            "processing"
        ][
            "export"
        ] = {
            "status": "exported",
            "output_path": str(
                output_path
            )
        }

    report_summary(
        photos,
        output_directory
    )