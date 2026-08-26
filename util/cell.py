from collections import defaultdict


def photo_fits_cell(
    photo: dict,
    cell: dict
) -> bool:
    """
    Return True when the photo fits inside the cell
    without downscaling.

    Photo dimensions are expected to have been
    recorded by the packing stage in:

        photo["processing"]["pack"]
    """
    pack = (
        photo[
            "processing"
        ][
            "pack"
        ]
    )

    return (
        pack["source_width"]
        <= cell["width"]
        and
        pack["source_height"]
        <= cell["height"]
    )


def build_cell_classes(
    cells: list[dict]
) -> dict[tuple[int, int], list[int]]:
    """
    Group cells having identical dimensions.

    The dictionary key is:

        (width, height)

    The value is the list of actual cell indices
    having those dimensions.

    Example:

        {
            (3200, 4800): [0],
            (3200, 2400): [1, 2]
        }
    """
    classes = defaultdict(
        list
    )

    for index, cell in enumerate(
        cells
    ):
        key = (
            cell["width"],
            cell["height"]
        )

        classes[
            key
        ].append(
            index
        )

    return dict(
        classes
    )


def assign_cells(
    photos: list[dict],
    cells: list[dict]
) -> list[int] | None:
    """
    Find a complete one-to-one assignment of
    photos to cells.

    Cells having identical dimensions are treated
    as equivalent during the search. This avoids
    exploring assignments that differ only by
    swapping geometrically identical cells.

    Returns a list where:

        result[photo_index] = cell_index

    Example:

        [2, 0, 1]

    means:

        photo 0 -> cell 2
        photo 1 -> cell 0
        photo 2 -> cell 1

    Returns None when no complete assignment exists.
    """
    if len(
        photos
    ) != len(
        cells
    ):
        return None

    if not photos:
        return []

    cell_classes = build_cell_classes(
        cells
    )

    #
    # Use deterministic ordering of dimension
    # classes.
    #
    class_keys = sorted(
        cell_classes.keys(),
        key=lambda key: (
            key[0] * key[1],
            key[0],
            key[1]
        ),
        reverse=True
    )

    capacities = {
        key: len(
            cell_classes[
                key
            ]
        )
        for key in class_keys
    }

    #
    # class_assignment[i] contains the dimension
    # class assigned to photos[i].
    #
    class_assignment = [
        None
    ] * len(
        photos
    )

    def assign_photo(
        photo_index: int
    ) -> bool:
        if photo_index == len(
            photos
        ):
            return True

        photo = photos[
            photo_index
        ]

        for key in class_keys:
            if capacities[
                key
            ] == 0:
                continue

            width, height = key

            #
            # We only need the dimensions when
            # testing a class. Position is irrelevant.
            #
            cell = {
                "width": width,
                "height": height,
            }

            if not photo_fits_cell(
                photo,
                cell
            ):
                continue

            capacities[
                key
            ] -= 1

            class_assignment[
                photo_index
            ] = key

            if assign_photo(
                photo_index + 1
            ):
                return True

            class_assignment[
                photo_index
            ] = None

            capacities[
                key
            ] += 1

        return False

    if not assign_photo(
        0
    ):
        return None

    #
    # Expand dimension-class assignments back
    # into actual physical cell indices.
    #
    available_cells = {
        key: list(
            cell_classes[
                key
            ]
        )
        for key in class_keys
    }

    result = []

    for key in class_assignment:
        cell_index = (
            available_cells[
                key
            ].pop(
                0
            )
        )

        result.append(
            cell_index
        )

    return result