from pathlib import Path

import yaml

from util.image import get_photo_dimensions


AR_TYPES = (
    "extreme_portrait",
    "portrait",
    "balanced",
    "landscape",
    "extreme_landscape",
)


AR_WEIGHTS = {
    "extreme_portrait": 3,
    "portrait": 1,
    "balanced": 1,
    "landscape": 1,
    "extreme_landscape": 3,
}


def validate_config(
    config: dict,
) -> None:
    frame = config.get(
        "frame"
    )

    if not isinstance(
        frame,
        dict,
    ):
        raise ValueError(
            "pack requires frame configuration"
        )

    frame_width = frame.get(
        "width"
    )

    frame_height = frame.get(
        "height"
    )

    if not isinstance(
        frame_width,
        int,
    ):
        raise ValueError(
            "pack frame.width must be an integer"
        )

    if not isinstance(
        frame_height,
        int,
    ):
        raise ValueError(
            "pack frame.height must be an integer"
        )

    if (
        frame_width <= 0
        or frame_height <= 0
    ):
        raise ValueError(
            "pack frame dimensions must be positive"
        )

    thresholds = config.get(
        "ar"
    )

    if not isinstance(
        thresholds,
        dict,
    ):
        raise ValueError(
            "pack requires ar configuration"
        )

    required_thresholds = (
        "extreme_portrait_max",
        "portrait_max",
        "landscape_min",
        "extreme_landscape_min",
    )

    for name in required_thresholds:
        if name not in thresholds:
            raise ValueError(
                f"pack ar configuration missing: {name}"
            )

    minimum_scaling = config.get(
        "minimum_scaling"
    )

    if not isinstance(
        minimum_scaling,
        (int, float),
    ):
        raise ValueError(
            "pack requires minimum_scaling"
        )

    if not (
        0
        < minimum_scaling
        <= 1
    ):
        raise ValueError(
            "pack minimum_scaling must be "
            "greater than 0 and no greater than 1"
        )

    grouping = config.get(
        "grouping",
        "monthly",
    )

    if grouping not in (
        "daily",
        "monthly",
    ):
        raise ValueError(
            "pack grouping must be "
            "'daily' or 'monthly'"
        )


def photo_matches_cell(
    photo: dict,
    cell: dict,
    config: dict,
    allow_any_ar: bool = False,
) -> bool:
    pack = (
        photo["processing"]
             ["pack"]
    )

    if (
        not allow_any_ar
        and pack["type"] != cell["type"]
    ):
        return False

    scale = max(
        cell["width"] / pack["width"],
        cell["height"] / pack["height"],
    )

    minimum_scaling = (
        0.0
        if allow_any_ar
        else config["minimum_scaling"]
    )

    return scale >= minimum_scaling


def match_photos_to_template(
    photos: list[dict],
    template: dict,
    config: dict,
) -> list[dict] | None:
    cells = template["cells"]

    allow_any_ar = (
        len(cells) == 1
        and template["name"] == "full"
    )

    def match_cell(
        cell_index: int,
        available: list[dict],
        selected: list[dict],
    ) -> list[dict] | None:
        if cell_index == len(cells):
            return selected

        cell = cells[cell_index]

        for photo in available:
            if not photo_matches_cell(
                photo,
                cell,
                config,
                allow_any_ar=allow_any_ar,
            ):
                continue

            remaining = [
                candidate
                for candidate in available
                if candidate is not photo
            ]

            result = match_cell(
                cell_index + 1,
                remaining,
                selected + [photo],
            )

            if result is not None:
                return result

        return None

    return match_cell(
        0,
        photos,
        [],
    )


def classify_photos(
    context: dict,
    groups: dict,
    config: dict,
) -> None:
    for group, photos in groups.items():
        for photo in photos:
            width, height = get_photo_dimensions(
                context,
                photo,
            )

            if width <= 0 or height <= 0:
                raise ValueError(
                    f"Invalid photo dimensions: "
                    f"{width}x{height}"
                )

            ar = width / height

            ar_type = classify_aspect_ratio(
                ar,
                config,
            )

            processing = photo.setdefault(
                "processing",
                {}
            )

            processing["pack"] = {
                "width": width,
                "height": height,
                "ar": round(ar, 3),
                "type": ar_type,
                "group": group,
            }


def report_photo_groups(
    groups: dict,
    matches: dict,
    assignments: dict,
    photo_indices: dict,
) -> None:
    print(
        "\nPacking photo groups:"
    )

    for group, photos in groups.items():
        by_type = {
            ar_type: []
            for ar_type in AR_TYPES
        }

        for photo in photos:
            ar_type = (
                photo["processing"]
                     ["pack"]
                     ["type"]
            )

            by_type[ar_type].append(
                photo_indices[id(photo)]
            )

        print(
            f"\n{group}:"
        )

        print(
            f"  photos: {len(photos)}"
        )

        for ar_type in AR_TYPES:
            indices = by_type[ar_type]

            if indices:
                print(
                    f"  {ar_type:<20}"
                    f"{len(indices):>3}  "
                    f"{indices}"
                )

        print(
            "\n  matching_templates:"
        )

        for match in matches[group]:
            print(
                f"    {match['cells']}/"
                f"{match['name']} "
                f"(priority={match['priority']})"
            )

        print(
            "\n  assigned_templates:"
        )

        for assignment in assignments[group]:
            print(
                f"    {assignment['cells']}/"
                f"{assignment['template']} "
                f"(priority={assignment['priority']}): "
                f"{assignment['photos']}"
            )


def get_template_requirements(
    template: dict,
) -> dict:
    requirements = {
        ar_type: 0
        for ar_type in AR_TYPES
    }

    for cell in template["cells"]:
        requirements[cell["type"]] += 1

    return requirements


def get_templates_by_priority(
    derived: dict,
) -> list[tuple[int, dict]]:
    """
    Return every derived template in greedy
    selection order.

    Ordering:
      1. higher priority
      2. higher cell count
      3. original YAML order

    Python sorting is stable, so templates
    with identical priority and cell count
    retain their YAML ordering.
    """
    ordered = []

    for cell_count, templates in (
        derived["templates"].items()
    ):
        for template in templates:
            ordered.append(
                (
                    cell_count,
                    template,
                )
            )

    ordered.sort(
        key=lambda item: (
            -item[1]["priority"],
            -item[0],
        )
    )

    return ordered


def find_matching_templates(
    groups: dict,
    derived: dict,
    config: dict,
) -> dict:
    matches = {}

    ordered_templates = (
        get_templates_by_priority(
            derived
        )
    )

    for group, photos in groups.items():
        group_matches = []

        for (
            cell_count,
            template,
        ) in ordered_templates:
            if cell_count > len(photos):
                continue

            selected = match_photos_to_template(
                photos,
                template,
                config,
            )

            if selected is not None:
                group_matches.append(
                    {
                        "cells": cell_count,
                        "name": template["name"],
                        "priority": template[
                            "priority"
                        ],
                    }
                )

        matches[group] = group_matches

    return matches


def classify_aspect_ratio(
    ar: float,
    config: dict,
) -> str:
    thresholds = config[
        "ar"
    ]

    if ar <= thresholds["extreme_portrait_max"]:
        return "extreme_portrait"

    if ar <= thresholds["portrait_max"]:
        return "portrait"

    if ar < thresholds["landscape_min"]:
        return "balanced"

    if ar < thresholds["extreme_landscape_min"]:
        return "landscape"

    return "extreme_landscape"


def load_templates(
    layouts_path: Path,
) -> dict:
    with layouts_path.open(
        "r",
        encoding="utf-8",
    ) as file:
        layouts = yaml.safe_load(file)

    if not isinstance(layouts, dict):
        raise ValueError(
            f"Invalid layouts configuration: "
            f"{layouts_path}"
        )

    pack = layouts.get("pack")

    if not isinstance(pack, dict):
        raise ValueError(
            f"Layouts configuration contains "
            f"no pack section: "
            f"{layouts_path}"
        )

    templates = pack.get(
        "templates"
    )

    if not isinstance(templates, dict):
        raise ValueError(
            f"Layouts configuration contains "
            f"no templates: "
            f"{layouts_path}"
        )

    return templates


def derive_cell(
    cell: dict,
    config: dict,
) -> dict:
    frame = config[
        "frame"
    ]

    frame_width = frame[
        "width"
    ]

    frame_height = frame[
        "height"
    ]

    x1 = round(
        cell["x"] * frame_width
    )

    y1 = round(
        cell["y"] * frame_height
    )

    x2 = round(
        (cell["x"] + cell["width"])
        * frame_width
    )

    y2 = round(
        (cell["y"] + cell["height"])
        * frame_height
    )

    width = x2 - x1
    height = y2 - y1

    if width <= 0 or height <= 0:
        raise ValueError(
            f"Invalid derived cell dimensions: "
            f"{width}x{height}"
        )

    ar = width / height

    ar_type = classify_aspect_ratio(
        ar,
        config,
    )

    return {
        "x": x1,
        "y": y1,
        "width": width,
        "height": height,
        "ar": round(ar, 3),
        "type": ar_type,
        "weight": AR_WEIGHTS[
            ar_type
        ],
    }


def derive_templates(
    templates: dict,
    config: dict,
) -> dict:
    derived_templates = {}

    for cell_count, layouts in (
        templates.items()
    ):
        derived_layouts = []

        for layout in layouts:
            cells = [
                derive_cell(
                    cell,
                    config,
                )
                for cell in layout[
                    "cells"
                ]
            ]

            priority = sum(
                cell["weight"]
                for cell in cells
            )

            derived_layouts.append(
                {
                    "name": layout["name"],
                    "priority": priority,
                    "cells": cells,
                }
            )

        derived_templates[
            cell_count
        ] = derived_layouts

    return derived_templates


def derive_layouts(
    templates: dict,
    config: dict,
) -> dict:
    frame = config[
        "frame"
    ]

    frame_width = frame[
        "width"
    ]

    frame_height = frame[
        "height"
    ]

    frame_ar = (
        frame_width
        / frame_height
    )

    return {
        "frame": {
            "width": frame_width,
            "height": frame_height,
            "ar": round(
                frame_ar,
                2,
            ),
        },
        "templates": derive_templates(
            templates,
            config,
        ),
    }


def report_summary(
    derived: dict,
) -> None:
    frame = derived["frame"]

    template_count = sum(
        len(templates)
        for templates
        in derived[
            "templates"
        ].values()
    )

    print(
        "\nPacking layouts:"
    )

    print(
        f"  frame:      "
        f"{frame['width']} x "
        f"{frame['height']}"
    )

    print(
        f"  templates:  "
        f"{template_count}"
    )

    print(
        "\nDerived packing layouts:"
    )

    print(
        yaml.safe_dump(
            derived,
            sort_keys=False,
        )
    )


def assign_templates(
    groups: dict,
    derived: dict,
    photo_indices: dict,
    config: dict,
) -> dict:
    assignments = {}

    ordered_templates = (
        get_templates_by_priority(
            derived
        )
    )

    for group, photos in groups.items():
        unused = list(
            photos
        )

        group_assignments = []

        while unused:
            remaining_count = len(
                unused
            )

            selected_template = None
            selected_photos = None
            selected_cell_count = None

            for (
                cell_count,
                template,
            ) in ordered_templates:
                if (
                    cell_count
                    > remaining_count
                ):
                    continue

                matched = (
                    match_photos_to_template(
                        unused,
                        template,
                        config,
                    )
                )

                if matched is None:
                    continue

                selected_template = (
                    template
                )

                selected_photos = (
                    matched
                )

                selected_cell_count = (
                    cell_count
                )

                break

            if selected_template is None:
                raise ValueError(
                    f"No packing template "
                    f"available for group "
                    f"{group}"
                )

            for photo in selected_photos:
                unused.remove(
                    photo
                )

            indices = [
                photo_indices[
                    id(photo)
                ]
                for photo
                in selected_photos
            ]

            group_assignments.append(
                {
                    "cells": (
                        selected_cell_count
                    ),
                    "template": (
                        selected_template[
                            "name"
                        ]
                    ),
                    "priority": (
                        selected_template[
                            "priority"
                        ]
                    ),
                    "photos": indices,
                }
            )

            for (
                cell_index,
                photo,
            ) in enumerate(
                selected_photos
            ):
                photo[
                    "processing"
                ][
                    "pack"
                ][
                    "used"
                ] = True

                photo[
                    "processing"
                ][
                    "pack"
                ][
                    "assignment"
                ] = {
                    "template": (
                        selected_template[
                            "name"
                        ]
                    ),
                    "cells": (
                        selected_cell_count
                    ),
                    "priority": (
                        selected_template[
                            "priority"
                        ]
                    ),
                    "cell": (
                        cell_index
                    ),
                }

        assignments[
            group
        ] = group_assignments

    return assignments


def get_assigned_template(
    derived: dict,
    assignment: dict,
) -> dict:
    cell_count = assignment[
        "cells"
    ]

    template_name = assignment[
        "template"
    ]

    for template in (
        derived["templates"][
            cell_count
        ]
    ):
        if (
            template["name"]
            == template_name
        ):
            return template

    raise ValueError(
        f"Packing template not found: "
        f"{cell_count}/"
        f"{template_name}"
    )


def find_layouts_file(
    config: dict,
) -> Path:
    conf_directory = (
        Path(__file__)
        .resolve()
        .parent
        .parent
        / "conf"
    )

    # Explicit layout file override
    if "layouts" in config:
        layouts_path = conf_directory / config["layouts"]

        if not layouts_path.is_file():
            raise FileNotFoundError(
                f"Layout YAML file not found: "
                f"{layouts_path}"
            )

        return layouts_path

    # Automatic selection by aspect ratio
    frame = config["frame"]
    target_ar = frame["width"] / frame["height"]

    matches = []

    for path in sorted(conf_directory.glob("*.yaml")):
        if "layout" not in path.name.lower():
            continue

        with path.open(
            "r",
            encoding="utf-8",
        ) as file:
            data = yaml.safe_load(file)

        if not isinstance(data, dict):
            continue

        pack = data.get("pack")

        if not isinstance(pack, dict):
            continue

        aspect_ratio = pack.get("aspect_ratio")

        if not isinstance(aspect_ratio, (int, float)):
            continue

        if abs(aspect_ratio - target_ar) < 0.001:
            matches.append(path)

    if not matches:
        raise ValueError(
            "No layout YAML file matches "
            f"target frame aspect ratio "
            f"{target_ar:.4f}"
        )

    return min(
        matches,
        key=lambda path: len(path.name),
    )

def is_explicit_group(
    group: tuple,
) -> bool:
    return any(
        value is not None
        for field, value in group[1:]
    )

def select_best_template(
    aspect_ratios: list[float],
    templates: list[dict],
) -> tuple[dict, list[int]] | None:
    """
    Select the template that minimizes the mean
    squared aspect-ratio difference.

    Return the selected template and a list of
    original photo indices in template cell order.

    Ties preserve the original photo order and
    template order.

    Return None if no compatible template exists.
    """
    count = len(aspect_ratios)

    if count == 0:
        return None

    photo_order = sorted(
        range(count),
        key=lambda index: aspect_ratios[index],
    )

    best_template = None
    best_assignment = None
    best_error = float("inf")

    for template in templates:
        cells = template["cells"]

        if len(cells) != count:
            continue

        cell_ratios = [
            cell["width"] / cell["height"]
            for cell in cells
        ]

        cell_order = sorted(
            range(count),
            key=lambda index: cell_ratios[index],
        )

        error = sum(
            (
                aspect_ratios[photo_index]
                - cell_ratios[cell_index]
            ) ** 2
            for photo_index, cell_index in zip(
                photo_order,
                cell_order,
            )
        ) / count

        if error < best_error:
            assignment = [0] * count

            for photo_index, cell_index in zip(
                photo_order,
                cell_order,
            ):
                assignment[cell_index] = photo_index

            best_template = template
            best_assignment = assignment
            best_error = error

    if best_template is None:
        return None

    return (
        best_template,
        best_assignment,
    )