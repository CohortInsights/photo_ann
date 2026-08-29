from util.time_group import group_photos


def validate_config(
    config: dict,
) -> None:
    grouping = config.get(
        "grouping"
    )

    if not isinstance(
        grouping,
        dict,
    ):
        raise ValueError(
            "cluster requires grouping configuration"
        )

    by_time = grouping.get(
        "by_time",
        "monthly",
    )

    if by_time not in (
        "daily",
        "monthly",
    ):
        raise ValueError(
            "cluster grouping.by_time must be "
            "'daily' or 'monthly'"
        )

    by_fields = grouping.get(
        "by_fields",
        [],
    )

    if not isinstance(
        by_fields,
        list,
    ):
        raise ValueError(
            "cluster grouping.by_fields "
            "must be a list"
        )

    for field in by_fields:
        if not isinstance(
            field,
            str,
        ) or not field:
            raise ValueError(
                "cluster grouping.by_fields "
                "must contain field names"
            )


def get_group_values(
    photo: dict,
    fields: list[str],
) -> tuple:
    user = (
        photo.get(
            "metadata",
            {}
        )
        .get(
            "canonical",
            {}
        )
        .get(
            "user",
            {}
        )
    )

    values = []

    for field in fields:
        value = user.get(
            field
        )

        if value is None:
            values.append(
                None
            )
            continue

        value = str(
            value
        ).strip()

        values.append(
            value or None
        )

    return tuple(
        values
    )


def make_group_key(
    time_group: str,
    fields: list[str],
    values: tuple,
) -> tuple:
    return (
        time_group,
        *(
            (
                field,
                value,
            )
            for field, value in zip(
                fields,
                values,
            )
        ),
    )


def cluster_time_group(
    time_group: str,
    photos: list[dict],
    fields: list[str],
) -> dict:
    groups = {}

    for photo in photos:
        values = get_group_values(
            photo,
            fields,
        )

        group = make_group_key(
            time_group,
            fields,
            values,
        )

        groups.setdefault(
            group,
            []
        ).append(
            photo
        )

    return groups


def report_clusters(
    groups: dict,
    by_time: str,
    photo_indices: dict,
) -> None:
    print(
        "\nPhoto clusters:"
    )

    for group, photos in groups.items():
        time_value = group[0]

        parts = [
            f"{by_time}={time_value}"
        ]

        for field, value in group[1:]:
            parts.append(
                f"{field}={value}"
            )

        indices = [
            photo_indices[
                id(photo)
            ]
            for photo in photos
        ]

        print(
            f"  {', '.join(parts)}: "
            f"{indices}"
        )


def process(
    context: dict,
    config: dict,
) -> None:
    validate_config(
        config
    )

    photos = context.get(
        "photos",
        []
    )

    grouping = config[
        "grouping"
    ]

    by_time = grouping.get(
        "by_time",
        "monthly",
    )

    by_fields = grouping.get(
        "by_fields",
        [],
    )

    time_groups = group_photos(
        photos,
        by_time,
    )

    groups = {}

    for time_group, time_photos in (
        time_groups.items()
    ):
        clustered = cluster_time_group(
            time_group,
            time_photos,
            by_fields,
        )

        groups.update(
            clustered
        )

    context["groups"] = groups

    if config.get(
        "report",
        False,
    ):
        photo_indices = {
            id(photo): index
            for index, photo
            in enumerate(
                photos
            )
        }

        report_clusters(
            groups,
            by_time,
            photo_indices,
        )