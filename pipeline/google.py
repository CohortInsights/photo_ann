import json
from pathlib import Path

from util.image import get_photo_datetime


def parse_canonical(metadata: dict) -> dict:
    geo = metadata.get("geoData", {})

    return {
        "source": {
            "filename": metadata.get("title")
        },
        "photo": {
            "taken_time": metadata.get(
                "photoTakenTime",
                {}
            ).get("timestamp")
        },
        "description": metadata.get(
            "description",
            ""
        ),
        "location": {
            "latitude": geo.get("latitude"),
            "longitude": geo.get("longitude"),
            "altitude": geo.get("altitude")
        },
        "google": {
            "creation_time": metadata.get(
                "creationTime",
                {}
            ).get("timestamp"),
            "image_views": metadata.get("imageViews"),
            "archived": metadata.get("archived"),
            "url": metadata.get("url"),
            "origin": metadata.get(
                "googlePhotosOrigin",
                {}
            )
        },
        "user": {},
        "derived": {}
    }


def read_metadata(
    metadata_path: Path
) -> dict:
    with metadata_path.open(
        "r",
        encoding="utf-8"
    ) as f:
        return json.load(f)


def find_metadata_file(
    image_path: Path
) -> Path | None:
    metadata_path = image_path.with_name(
        image_path.name
        + ".supplemental-metadata.json"
    )

    if metadata_path.exists():
        return metadata_path

    return None


def get_nested_value(
    data: dict,
    path: str
):
    value = data

    for part in path.split("."):
        if not isinstance(
            value,
            dict
        ):
            return None

        value = value.get(part)

    return value


def value_is_present(
    value
) -> bool:
    """
    Determine whether a canonical metadata value is present.

    Numeric zero and False are valid values and therefore count
    as present. Empty strings, empty dictionaries, and None do not.
    """
    if value is None:
        return False

    if isinstance(
        value,
        str
    ):
        return bool(
            value.strip()
        )

    if isinstance(
        value,
        (dict, list)
    ):
        return bool(value)

    return True


def report_metadata_completeness(
    photos: list[dict]
) -> None:
    fields = [
        "source.filename",
        "photo.taken_time",
        "description",
        "location.latitude",
        "location.longitude",
        "location.altitude",
        "google.creation_time",
        "google.image_views",
        "google.archived",
        "google.url",
        "google.origin",
    ]

    total = len(photos)

    print(
        "\nGoogle metadata completeness:"
    )

    for field in fields:
        count = 0

        for photo in photos:
            canonical = (
                photo[
                    "metadata"
                ][
                    "canonical"
                ]
            )

            value = get_nested_value(
                canonical,
                field
            )

            if value_is_present(
                value
            ):
                count += 1

        print(
            f"  {field:<24} {count}/{total}"
        )


def process(
    context: dict,
    config: dict
) -> None:
    input_directory = Path(
        config["input_directory"]
    )

    file_types = {
        extension.lower().lstrip(".")
        for extension in config.get(
            "file_types",
            []
        )
    }

    photos = []

    for path in sorted(
        input_directory.iterdir()
    ):
        if not path.is_file():
            continue

        extension = (
            path.suffix
            .lower()
            .lstrip(".")
        )

        if extension not in file_types:
            continue

        metadata_path = find_metadata_file(
            path
        )

        if metadata_path is None:
            print(
                "WARNING: No Google metadata "
                f"found for: {path.name}"
            )
            continue

        google_metadata = read_metadata(
            metadata_path
        )

        canonical = parse_canonical(
            google_metadata
        )

        photos.append(
            {
                "source": {
                    "image_path": str(path),
                    "metadata_path": str(
                        metadata_path
                    )
                },
                "metadata": {
                    "canonical": canonical
                }
            }
        )

    photos.sort(
        key=get_photo_datetime
    )

    context["photos"] = photos

    if config.get(
        "report_metadata",
        False
    ):
        report_metadata_completeness(
            photos
        )