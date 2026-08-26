from util.image import get_photo_dimensions
from util.cell import assign_cells
from util.image import get_photo_dimensions, get_photo_datetime
from datetime import date, datetime
from itertools import combinations
from pathlib import Path

def build_layout_geometry(
    layouts: dict,
    frame_width: int,
    frame_height: int
) -> dict[int, list[dict]]:
    """
    Convert normalized layout definitions into
    pixel geometry for the selected frame size.
    """
    geometry = {}

    for (
        photo_count,
        configured_layouts
    ) in layouts.items():

        photo_count = int(
            photo_count
        )

        geometry[
            photo_count
        ] = []

        for layout in configured_layouts:
            cells = []

            for cell in layout[
                "cells"
            ]:
                x = round(
                    float(
                        cell["x"]
                    )
                    * frame_width
                )

                y = round(
                    float(
                        cell["y"]
                    )
                    * frame_height
                )

                width = round(
                    float(
                        cell["width"]
                    )
                    * frame_width
                )

                height = round(
                    float(
                        cell["height"]
                    )
                    * frame_height
                )

                cells.append(
                    {
                        "x": x,
                        "y": y,
                        "width": width,
                        "height": height,
                    }
                )

            geometry[
                photo_count
            ].append(
                {
                    "name": layout[
                        "name"
                    ],
                    "cells": cells,
                }
            )

    return geometry

def find_layout_assignment(
    photos: list[dict],
    layouts: list[dict]
) -> tuple[dict, list[int]] | None:
    """
    Find the first configured layout that can
    accommodate all supplied photos.

    Returns:

        (layout, cell_assignment)

    where cell_assignment maps each photo index
    to an actual cell index.

    Returns None when no configured layout can
    accommodate the complete photo group.
    """
    for layout in layouts:
        assignment = assign_cells(
            photos,
            layout["cells"]
        )

        if assignment is not None:
            return (
                layout,
                assignment
            )

    return None



def validate_layouts(
    layouts: dict
) -> dict[int, int]:
    """
    Validate configured layouts and return
    the number of layouts available for each
    supported photo count.
    """
    layout_counts = {}

    for (
        photo_count,
        configured_layouts
    ) in layouts.items():

        photo_count = int(
            photo_count
        )

        if photo_count < 1:
            raise ValueError(
                "Layout photo count must "
                "be at least 1"
            )

        if not isinstance(
            configured_layouts,
            list
        ):
            raise ValueError(
                f"Layouts for {photo_count} "
                "photos must be a list"
            )

        for layout in configured_layouts:
            name = layout.get(
                "name"
            )

            if not name:
                raise ValueError(
                    f"A {photo_count}-photo "
                    "layout does not define "
                    "a name"
                )

            cells = layout.get(
                "cells",
                []
            )

            if len(cells) != photo_count:
                raise ValueError(
                    f"Layout '{name}' defines "
                    f"{len(cells)} cells but "
                    f"requires {photo_count}"
                )

            for cell in cells:
                for field in (
                    "x",
                    "y",
                    "width",
                    "height",
                ):
                    if field not in cell:
                        raise ValueError(
                            f"Layout '{name}' cell "
                            f"does not define "
                            f"'{field}'"
                        )

                x = float(
                    cell["x"]
                )

                y = float(
                    cell["y"]
                )

                width = float(
                    cell["width"]
                )

                height = float(
                    cell["height"]
                )

                if (
                    x < 0
                    or y < 0
                    or width <= 0
                    or height <= 0
                ):
                    raise ValueError(
                        f"Layout '{name}' contains "
                        "invalid cell geometry"
                    )

                tolerance = 0.001

                if (
                    x + width
                    > 1.0 + tolerance
                    or y + height
                    > 1.0 + tolerance
                ):
                    raise ValueError(
                        f"Layout '{name}' contains "
                        "a cell outside the frame"
                    )

        layout_counts[
            photo_count
        ] = len(
            configured_layouts
        )

    return layout_counts


def determine_frame_dimensions(
    photos: list[dict],
    config: dict
) -> tuple[int, int]:
    """
    Determine the common frame dimensions.

    Begin with the configured minimum frame
    size and repeatedly double both dimensions
    until the frame is at least as wide and
    as high as every source photo.
    """
    frame_config = config[
        "frame"
    ]

    frame_width = int(
        frame_config[
            "min_width"
        ]
    )

    frame_height = int(
        frame_config[
            "min_height"
        ]
    )

    if (
        frame_width <= 0
        or frame_height <= 0
    ):
        raise ValueError(
            "Frame dimensions must "
            "be greater than zero"
        )

    if not photos:
        return (
            frame_width,
            frame_height
        )

    max_photo_width = max(
        photo[
            "processing"
        ][
            "pack"
        ][
            "source_width"
        ]
        for photo in photos
    )

    max_photo_height = max(
        photo[
            "processing"
        ][
            "pack"
        ][
            "source_height"
        ]
        for photo in photos
    )

    while (
        frame_width < max_photo_width
        or frame_height < max_photo_height
    ):
        frame_width *= 2
        frame_height *= 2

    return (
        frame_width,
        frame_height
    )

def report_assignment_tests(
    photos: list[dict],
    layout_geometry: dict[int, list[dict]]
) -> None:
    """
    Exercise cell assignment logic against a
    few deterministic photo groups.

    This is diagnostic only.
    """
    print(
        "\nCell assignment tests:"
    )

    for photo_count in sorted(
        layout_geometry
    ):
        if len(photos) < photo_count:
            continue

        test_photos = photos[
            :photo_count
        ]

        result = find_layout_assignment(
            test_photos,
            layout_geometry[
                photo_count
            ]
        )

        if result is None:
            print(
                f"  {photo_count} photos: "
                "no valid assignment"
            )

            continue

        layout, assignment = result

        print(
            f"  {photo_count} photos: "
            f"{layout['name']} "
            f"{assignment}"
        )

def report_summary(
    photos: list[dict],
    layout_counts: dict[int, int],
    frame_width: int,
    frame_height: int,
    layout_geometry: dict[int, list[dict]]
) -> None:
    """
    Report packing setup and calculated
    pixel geometry for each layout.
    """
    print(
        "\nFrame packing setup:"
    )

    print(
        f"  input photos:       "
        f"{len(photos)}"
    )

    if photos:
        widths = [
            photo[
                "processing"
            ][
                "pack"
            ][
                "source_width"
            ]
            for photo in photos
        ]

        heights = [
            photo[
                "processing"
            ][
                "pack"
            ][
                "source_height"
            ]
            for photo in photos
        ]

        print(
            f"  width range:        "
            f"{min(widths)} - {max(widths)}"
        )

        print(
            f"  height range:       "
            f"{min(heights)} - {max(heights)}"
        )

    print(
        f"  frame dimensions:   "
        f"{frame_width} x {frame_height}"
    )

    print(
        "\nPacking layouts:"
    )

    for photo_count in sorted(
        layout_counts
    ):
        count = layout_counts[
            photo_count
        ]

        label = (
            "photo"
            if photo_count == 1
            else "photos"
        )

        print(
            f"  {photo_count} {label}: "
            f"{count}"
        )

    print(
        "\nLayout geometry:"
    )

    for photo_count in sorted(
        layout_geometry
    ):
        for layout in layout_geometry[
            photo_count
        ]:
            print(
                f"  {layout['name']}:"
            )

            for index, cell in enumerate(
                layout["cells"],
                start=1
            ):
                print(
                    f"    cell {index}: "
                    f"{cell['width']} x "
                    f"{cell['height']} "
                    f"at "
                    f"({cell['x']}, "
                    f"{cell['y']})"
                )

def parse_photo_date(
    value
) -> date:
    """
    Convert canonical taken_time into a date.

    Packing time windows operate at calendar-day
    resolution.
    """
    if isinstance(
        value,
        datetime
    ):
        return value.date()

    if isinstance(
        value,
        date
    ):
        return value

    if isinstance(
        value,
        (int, float)
    ):
        return datetime.fromtimestamp(
            value
        ).date()

    if isinstance(
        value,
        str
    ):
        value = value.strip()

        if value.isdigit():
            return datetime.fromtimestamp(
                int(value)
            ).date()

        if value.endswith("Z"):
            value = (
                value[:-1]
                + "+00:00"
            )

        return datetime.fromisoformat(
            value
        ).date()

    raise ValueError(
        "Unsupported photo.taken_time "
        f"value: {value!r}"
    )


def get_photo_date(
    photo: dict
) -> date:
    """
    Return the canonical calendar date for a photo.
    """
    taken_time = (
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

    return parse_photo_date(
        taken_time
    )


def find_time_window(
    photos: list[dict],
    photo_dates: list[date],
    center_index: int,
    max_day_gap: int
) -> list[int]:
    """
    Return indices of all photos within the configured
    calendar-day distance of the center photo.

    The center photo is always included.
    """
    center_date = photo_dates[
        center_index
    ]

    indices = [
        index
        for index, photo_date in enumerate(
            photo_dates
        )
        if abs(
            (
                photo_date
                - center_date
            ).days
        ) <= max_day_gap
    ]

    #
    # Preserve deterministic chronological order.
    #
    indices.sort(
        key=lambda index: (
            photo_dates[index],
            photos[index][
                "source"
            ].get(
                "filename",
                photos[index][
                    "source"
                ].get(
                    "image_path",
                    ""
                )
            ),
            index,
        )
    )

    return indices


def discover_valid_unique_groups(
    photos: list[dict],
    photo_dates: list,
    layout_geometry: dict[int, list[dict]],
    max_day_gap: int,
    max_photos_per_frame: int
) -> list[dict]:
    """
    Discover every unique valid photo group.

    Every photo is treated as the center of a time
    window. All combinations containing that center
    are examined.

    Group identity is represented by a frozenset of
    photo indices so duplicates discovered from
    different center photos are eliminated before
    repeated layout validation.

    Returns groups ordered by:

        descending photo count
        ascending photo indices
    """
    from itertools import combinations

    evaluated_groups: set[
        frozenset[int]
    ] = set()

    valid_groups: dict[
        frozenset[int],
        dict
    ] = {}

    for center_index in range(
        len(photos)
    ):
        window_indices = find_time_window(
            photos,
            photo_dates,
            center_index,
            max_day_gap
        )

        other_indices = [
            index
            for index in window_indices
            if index != center_index
        ]

        largest_group = min(
            max_photos_per_frame,
            len(window_indices)
        )

        for photo_count in range(
            largest_group,
            0,
            -1
        ):
            layouts = layout_geometry.get(
                photo_count
            )

            if not layouts:
                continue

            if photo_count == 1:
                other_combinations = [
                    ()
                ]

            else:
                other_combinations = combinations(
                    other_indices,
                    photo_count - 1
                )

            for other_combination in (
                other_combinations
            ):
                group_key = frozenset(
                    (
                        center_index,
                        *other_combination
                    )
                )

                #
                # This exact photo set has already
                # been evaluated from another center
                # photo or combination.
                #
                if group_key in evaluated_groups:
                    continue

                evaluated_groups.add(
                    group_key
                )

                photo_indices = sorted(
                    group_key
                )

                candidate_photos = [
                    photos[index]
                    for index in photo_indices
                ]

                result = find_layout_assignment(
                    candidate_photos,
                    layouts
                )

                if result is None:
                    continue

                (
                    layout,
                    assignment
                ) = result

                valid_groups[
                    group_key
                ] = {
                    "photo_count": (
                        len(group_key)
                    ),
                    "photo_indices": (
                        photo_indices
                    ),
                    "photo_set": (
                        group_key
                    ),
                    "layout": layout[
                        "name"
                    ],
                    "cell_assignment": (
                        assignment
                    ),
                }

    return sorted(
        valid_groups.values(),
        key=lambda group: (
            -group[
                "photo_count"
            ],
            tuple(
                group[
                    "photo_indices"
                ]
            ),
        )
    )

def select_packing_groups(
    valid_groups: list[dict],
    total_photos: int
) -> list[dict]:
    """
    Select packing groups while preserving strict
    chronological photo order.

    Beginning with the earliest unassigned photo,
    choose the largest valid group consisting of
    consecutive chronological photos.

    Because singleton groups exist for every photo,
    every photo will eventually be assigned.
    """
    groups_by_set = {
        group[
            "photo_set"
        ]: group
        for group in valid_groups
    }

    selected_groups = []

    photo_index = 0

    while photo_index < total_photos:

        selected_group = None

        largest_group = min(
            6,
            total_photos - photo_index
        )

        for photo_count in range(
            largest_group,
            0,
            -1
        ):
            photo_indices = range(
                photo_index,
                photo_index + photo_count
            )

            group_key = frozenset(
                photo_indices
            )

            group = groups_by_set.get(
                group_key
            )

            if group is None:
                continue

            selected_group = group
            break

        if selected_group is None:
            raise RuntimeError(
                "No valid packing group found "
                f"for photo index {photo_index}"
            )

        selected_groups.append(
            selected_group
        )

        photo_index += selected_group[
            "photo_count"
        ]

    return selected_groups

def report_selected_groups(
    selected_groups: list[dict],
    total_photos: int,
    max_photos_per_frame: int
) -> None:
    """
    Report the groups selected by the greedy
    packing algorithm.
    """
    print(
        "\nSelected packing groups:"
    )

    assigned_photos = 0

    for index, group in enumerate(
        selected_groups,
        start=1
    ):
        assigned_photos += group[
            "photo_count"
        ]

        print(
            f"  {index:3d}. "
            f"{group['photo_indices']} "
            f"layout={group['layout']}"
        )

    print(
        "\nSelected packing summary:"
    )

    for photo_count in range(
        max_photos_per_frame,
        0,
        -1
    ):
        group_count = sum(
            1
            for group in selected_groups
            if group[
                "photo_count"
            ] == photo_count
        )

        print(
            f"  {photo_count} photo"
            f"{'' if photo_count == 1 else 's'}: "
            f"{group_count}"
        )

    print(
        f"  output frames:    "
        f"{len(selected_groups)}"
    )

    print(
        f"  photos assigned:  "
        f"{assigned_photos}/{total_photos}"
    )

def report_valid_groups(
    groups: list[dict],
    max_photos_per_frame: int,
    report_all: bool = False,
    sample_count: int = 5
) -> None:
    """
    Report discovered valid groups.

    Normal reporting shows counts and a small
    deterministic sample.

    report_all=True prints every group.
    """
    print(
        "\nValidated packing groups:"
    )

    for photo_count in range(
        max_photos_per_frame,
        0,
        -1
    ):
        count = sum(
            group[
                "photo_count"
            ] == photo_count
            for group in groups
        )

        print(
            f"  {photo_count} photo"
            f"{'' if photo_count == 1 else 's'}: "
            f"{count}"
        )

    print(
        f"  total unique groups: "
        f"{len(groups)}"
    )

    print(
        "\nValidated group samples:"
    )

    for photo_count in range(
        max_photos_per_frame,
        0,
        -1
    ):
        matching_groups = [
            group
            for group in groups
            if group[
                "photo_count"
            ] == photo_count
        ]

        if not matching_groups:
            continue

        print(
            f"  {photo_count} photo"
            f"{'' if photo_count == 1 else 's'}:"
        )

        if report_all:
            displayed_groups = (
                matching_groups
            )
        else:
            displayed_groups = (
                matching_groups[
                    :sample_count
                ]
            )

        for group in displayed_groups:
            print(
                f"    "
                f"{group['photo_indices']} "
                f"layout={group['layout']}"
            )

        if (
            not report_all
            and len(
                matching_groups
            ) > sample_count
        ):
            remaining = (
                len(
                    matching_groups
                )
                - sample_count
            )

            print(
                f"    ... "
                f"{remaining} more"
            )

def report_candidate_discovery(
    photos: list[dict]
) -> None:
    """
    Report candidate discovery for every center photo.

    Photo indices are used as stable diagnostic IDs.
    """
    print(
        "\nCandidate discovery:"
    )

    for index, photo in enumerate(
        photos
    ):
        pack = (
            photo[
                "processing"
            ][
                "pack"
            ]
        )

        candidate_indices = pack.get(
            "candidate_photo_indices",
            []
        )

        print(
            f"  {index:3d}: "
            f"{pack['source_width']}x"
            f"{pack['source_height']} "
            f"window={pack['window_photo_count']}, "
            f"candidate={pack['candidate_photo_count']}, "
            f"group={candidate_indices}, "
            f"layout={pack['candidate_layout']}"
        )

def process(
    context: dict,
    config: dict
) -> None:
    """
    Analyze photos, discover valid packing groups,
    and greedily select a complete set of
    non-overlapping groups.

    Photos are sorted chronologically before any
    photo indices are assigned.
    """
    photos = context.get(
        "photos",
        []
    )

    #
    # Establish canonical chronological order before
    # assigning photo indices or discovering groups.
    #
    photos.sort(
        key=lambda photo: (
            get_photo_datetime(
                photo
            ),
            photo["source"].get(
                "filename",
                photo["source"].get(
                    "image_path",
                    ""
                )
            )
        )
    )

    layouts = config.get(
        "layouts",
        {}
    )

    if not layouts:
        raise ValueError(
            "Frame packing requires "
            "configured layouts"
        )

    grouping = config.get(
        "grouping",
        {}
    )

    max_day_gap = int(
        grouping.get(
            "max_day_gap",
            1
        )
    )

    max_photos_per_frame = int(
        grouping.get(
            "max_photos_per_frame",
            max(
                int(key)
                for key in layouts
            )
        )
    )

    layout_counts = validate_layouts(
        layouts
    )

    #
    # Determine source dimensions.
    #
    for photo in photos:
        (
            width,
            height
        ) = get_photo_dimensions(
            context,
            photo
        )

        photo.setdefault(
            "processing",
            {}
        )

        photo[
            "processing"
        ][
            "pack"
        ] = {
            "status": "analyzed",
            "source_width": width,
            "source_height": height,
            "largest_dimension": max(
                width,
                height
            ),
        }

    #
    # Determine the common output frame size.
    #
    (
        frame_width,
        frame_height
    ) = determine_frame_dimensions(
        photos,
        config
    )

    #
    # Convert normalized layouts to pixel geometry.
    #
    layout_geometry = build_layout_geometry(
        layouts,
        frame_width,
        frame_height
    )

    report_summary(
        photos,
        layout_counts,
        frame_width,
        frame_height,
        layout_geometry
    )

    #
    # Keep the cell-assignment diagnostic for now.
    #
    report_assignment_tests(
        photos,
        layout_geometry
    )

    #
    # Parse canonical dates once.
    #
    photo_dates = [
        get_photo_date(
            photo
        )
        for photo in photos
    ]

    #
    # Discover a compact set of unique valid groups.
    #
    valid_groups = discover_valid_unique_groups(
        photos,
        photo_dates,
        layout_geometry,
        max_day_gap,
        max_photos_per_frame
    )

    context[
        "pack_valid_groups"
    ] = valid_groups

    diagnostics = config.get(
        "diagnostics",
        {}
    )

    report_valid_groups(
        valid_groups,
        max_photos_per_frame,
        report_all=diagnostics.get(
            "report_groups",
            False
        )
    )

    #
    # Greedily select non-overlapping groups,
    # largest groups first.
    #
    selected_groups = select_packing_groups(
        valid_groups,
        len(
            photos
        )
    )

    context[
        "pack_selected_groups"
    ] = selected_groups

    report_selected_groups(
        selected_groups,
        len(
            photos
        ),
        max_photos_per_frame
    )