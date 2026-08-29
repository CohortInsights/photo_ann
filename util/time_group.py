from util.image import get_photo_datetime


def group_photos(
    photos: list[dict],
    grouping: str,
) -> dict:
    if grouping not in (
        "daily",
        "monthly",
    ):
        raise ValueError(
            "time grouping must be "
            "'daily' or 'monthly'"
        )

    groups = {}

    for photo in photos:
        taken_time = get_photo_datetime(
            photo
        )

        if taken_time is None:
            raise ValueError(
                "Photo has no canonical "
                "taken time"
            )

        if grouping == "daily":
            key = taken_time.strftime(
                "%Y-%m-%d"
            )
        else:
            key = taken_time.strftime(
                "%Y-%m"
            )

        groups.setdefault(
            key,
            []
        ).append(
            photo
        )

    return groups