from pathlib import Path

from PIL import Image

from util.image import (
    get_photo_datetime,
    write_image,
)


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
    print(
        f"  output directory: "
        f"{output_directory}"
    )
    print(
        f"  exported:         "
        f"{exported}/{len(photos)}"
    )


def build_exif(
    photo: dict
) -> Image.Exif:
    """
    Build EXIF metadata for the exported JPEG
    using canonical photo metadata.
    """
    taken_datetime = (
        get_photo_datetime(
            photo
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

def format_file_prefix(
    file_prefix: str,
    photo: dict,
    index: int,
) -> str:
    taken_datetime = get_photo_datetime(
        photo
    )

    year_month_day = (
        taken_datetime.strftime(
            "%Y_%b_%d"
        )
    )

    prefix = file_prefix.replace(
        "{photo.year_month_day}",
        year_month_day,
    )

    return prefix.format(
        index=index
    )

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

    for index, photo in enumerate(
        photos,
        start=1
    ):
        source_path = Path(
            photo[
                "source"
            ][
                "image_path"
            ]
        )

        if file_prefix:
            prefix = format_file_prefix(
                file_prefix,
                photo,
                index,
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

        exif = build_exif(
            photo
        )

        print(
            f"Exporting image {index}/{len(photos)}: "
            f"{output_path.name}",
            flush=True,
        )
        write_image(
            context,
            photo,
            output_path,
            exif=exif
        )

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

    if config.get(
        "report",
        False
    ):
        report_summary(
            photos,
            output_directory
        )