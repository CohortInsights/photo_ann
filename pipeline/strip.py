from io import BytesIO

import piexif

from util.image import get_image, set_image


XMP_HEADER = b"http://ns.adobe.com/xap/1.0/\x00"


def contains_picasa(value) -> bool:
    if isinstance(value, bytes):
        return b"picasa" in value.lower()

    if isinstance(value, str):
        return "picasa" in value.lower()

    return False


def strip_exif(
    jpeg_data: bytes,
    rules: set[str]
) -> tuple[bytes, set[str]]:
    """
    Strip selected EXIF metadata in memory.
    """
    removed = set()

    try:
        exif = piexif.load(jpeg_data)
    except piexif.InvalidImageDataError:
        return jpeg_data, removed

    changed = False

    #
    # Remove EXIF values containing Picasa references.
    #
    if "picasa" in rules:
        for ifd_name in ("0th", "Exif", "GPS", "Interop", "1st"):
            ifd = exif.get(ifd_name, {})

            tags_to_remove = [
                tag
                for tag, value in ifd.items()
                if contains_picasa(value)
            ]

            for tag in tags_to_remove:
                del ifd[tag]

            if tags_to_remove:
                removed.add("picasa")
                changed = True

    #
    # Remove embedded EXIF thumbnail.
    #
    if "legacy_exif_thumbnail" in rules:
        if exif.get("thumbnail") is not None:
            exif["thumbnail"] = None
            exif["1st"] = {}

            removed.add("legacy_exif_thumbnail")
            changed = True

    if not changed:
        return jpeg_data, removed

    exif_bytes = piexif.dump(exif)

    output = BytesIO()

    piexif.insert(
        exif_bytes,
        jpeg_data,
        output
    )

    return output.getvalue(), removed


def strip_picasa_xmp(
    jpeg_data: bytes
) -> tuple[bytes, bool]:
    """
    Remove XMP APP1 segments containing Picasa metadata.

    JPEG image data is copied unchanged.
    """
    if not jpeg_data.startswith(b"\xff\xd8"):
        return jpeg_data, False

    output = bytearray(b"\xff\xd8")
    pos = 2
    removed = False

    while pos < len(jpeg_data):
        marker_start = pos

        if jpeg_data[pos] != 0xFF:
            return jpeg_data, False

        pos += 1

        while pos < len(jpeg_data) and jpeg_data[pos] == 0xFF:
            pos += 1

        marker = jpeg_data[pos]
        pos += 1

        #
        # Start of Scan: copy all compressed image data unchanged.
        #
        if marker == 0xDA:
            output.extend(jpeg_data[marker_start:])
            break

        #
        # Standalone marker.
        #
        if marker == 0x01 or 0xD0 <= marker <= 0xD9:
            output.extend(jpeg_data[marker_start:pos])
            continue

        length = int.from_bytes(
            jpeg_data[pos:pos + 2],
            "big"
        )

        segment_end = pos + length

        payload = jpeg_data[
            pos + 2:segment_end
        ]

        is_picasa_xmp = (
            marker == 0xE1
            and payload.startswith(XMP_HEADER)
            and b"picasa" in payload.lower()
        )

        if is_picasa_xmp:
            removed = True
        else:
            output.extend(
                jpeg_data[marker_start:segment_end]
            )

        pos = segment_end

    return bytes(output), removed


def process_photo(
    context: dict,
    photo: dict,
    rules: set[str]
) -> list[str]:
    image = get_image(
        context,
        photo
    )

    data = image.getvalue()
    removed = set()

    #
    # EXIF stripping
    #
    data, exif_removed = strip_exif(
        data,
        rules
    )

    removed.update(exif_removed)

    #
    # XMP stripping
    #
    if "picasa_xmp" in rules:
        data, xmp_removed = strip_picasa_xmp(
            data
        )

        if xmp_removed:
            removed.add("picasa_xmp")

    set_image(
        context,
        photo,
        data
    )

    return sorted(removed)


def report_summary(
    photos: list[dict],
    rules: list[str]
) -> None:
    total = len(photos)

    print("\nMetadata stripping summary:")

    for rule in rules:
        count = sum(
            rule in photo
            .get("processing", {})
            .get("strip", {})
            .get("removed", [])
            for photo in photos
        )

        print(
            f"  {rule:<24} {count}/{total}"
        )


def process(
    context: dict,
    config: dict
) -> None:
    photos = context.get("photos", [])
    rules = config.get("metadata", [])

    rule_set = set(rules)

    for photo in photos:
        removed = process_photo(
            context,
            photo,
            rule_set
        )

        photo.setdefault(
            "processing",
            {}
        )

        photo["processing"]["strip"] = {
            "removed": removed
        }

    report_summary(
        photos,
        rules
    )