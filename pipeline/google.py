import json
import re
from pathlib import Path

from util.image import get_photo_datetime
from PIL import Image

def report_parsed_descriptions(
    photos: list[dict]
) -> None:
    reported = False
    warnings = []

    group_pattern = re.compile(
        r"(?:^|[.\n;])\s*group\b",
        re.IGNORECASE
    )

    for photo in photos:
        canonical = photo["metadata"]["canonical"]

        user = canonical.get("user", {})
        description = canonical.get("description") or ""

        filename = (
            canonical
            .get("source", {})
            .get("filename", "<unknown>")
        )

        #
        # Detect a possible group assignment that
        # was not successfully parsed.
        #
        if (
            group_pattern.search(description)
            and not user.get("group")
        ):
            warnings.append(
                (filename, description)
            )

        if not user:
            continue

        if not reported:
            print("\nParsed descriptions:")
            reported = True

        print(f"\n  {filename}")

        for key, value in user.items():
            print(f"    {key}: {value}")

    if warnings:
        print("\nWARNING: Possible malformed group assignments:")

        for filename, description in warnings:
            print(f"\n  {filename}")
            print(f"    Description: {description!r}")

        print(f"\n  Total warnings: {len(warnings)}")

def parse_description(
    description: str
) -> dict:
    if not description:
        return {}

    pattern = re.compile(
        r"(?:^|\.\s*)"
        r"([A-Za-z_][A-Za-z0-9_ ]*)"
        r"\s*[:;]\s*"
    )

    matches = list(
        pattern.finditer(description)
    )

    parsed = {}

    for index, match in enumerate(matches):
        key = (
            match.group(1)
            .strip()
            .lower()
            .replace(" ", "_")
        )

        value_start = match.end()

        if index + 1 < len(matches):
            value_end = matches[index + 1].start()
        else:
            value_end = len(description)

        value = (
            description[value_start:value_end]
            .strip()
            .rstrip(".")
            .strip()
        )

        #
        # Tolerate reversed syntax such as
        # "Group 23:" instead of "Group: 23".
        #
        if not value and "_" in key:
            key, value = key.rsplit("_", 1)

        parsed[key] = value

    return parsed

def find_effective_image_file(
    image_path: Path
) -> Path:
    edited_path = image_path.with_name(
        image_path.stem
        + "-edited"
        + image_path.suffix
    )

    if edited_path.exists():
        return edited_path

    return image_path

def report_crop_metadata(path: Path) -> None:
    with Image.open(path) as image:
        print(f"\n{path.name}")
        print(f"  size: {image.size}")

        exif = image.getexif()

        for key, value in exif.items():
            name = str(key).lower()

            if "crop" in name:
                print(f"  EXIF {key}: {value}")

        for key, value in image.info.items():
            key_lower = str(key).lower()

            if (
                "xmp" in key_lower
                or "crop" in key_lower
                or key_lower == "xml"
            ):
                print(f"  INFO {key}: {value}")

def parse_canonical(
    metadata: dict
) -> dict:
    geo = metadata.get(
        "geoData",
        {}
    )

    description = metadata.get(
        "description",
        ""
    )

    return {
        "source": {
            "filename": metadata.get(
                "title"
            )
        },
        "photo": {
            "taken_time": metadata.get(
                "photoTakenTime",
                {}
            ).get(
                "timestamp"
            )
        },
        "description": description,
        "location": {
            "latitude": geo.get(
                "latitude"
            ),
            "longitude": geo.get(
                "longitude"
            ),
            "altitude": geo.get(
                "altitude"
            )
        },
        "google": {
            "creation_time": metadata.get(
                "creationTime",
                {}
            ).get(
                "timestamp"
            ),
            "image_views": metadata.get(
                "imageViews"
            ),
            "archived": metadata.get(
                "archived"
            ),
            "url": metadata.get(
                "url"
            ),
            "origin": metadata.get(
                "googlePhotosOrigin",
                {}
            )
        },
        "user": parse_description(
            description
        ),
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

        #
        # Google Takeout may export an edited rendition as
        # "<original>-edited.jpg".  Do not treat that as a
        # separate logical photo.  The original file is the
        # one associated with the Google JSON sidecar.
        #
        if path.stem.lower().endswith(
            "-edited"
        ):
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

        #
        # If Google Takeout supplied an edited rendition,
        # use that file as the effective image source.
        # Otherwise use the original image.
        #
        edited_path = path.with_name(
            path.stem
            + "-edited"
            + path.suffix
        )

        if edited_path.exists():
            image_path = edited_path
        else:
            image_path = path

        photos.append(
            {
                "source": {
                    "image_path": str(
                        image_path
                    ),
                    "original_image_path": str(
                        path
                    ),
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

        report_parsed_descriptions(
            photos
        )
