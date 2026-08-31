
from copy import deepcopy
from pathlib import Path

from util.time_group import group_photos

from PIL import (
    Image,
    ImageDraw,
)
import yaml

from util.fill import fill_image
from util.image import (
    get_photo_datetime,
    get_photo_dimensions,
    get_pillow_image,
    set_pillow_image,
)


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


def draw_cell_borders(
    image: Image.Image,
    cells: list[dict],
    config: dict,
) -> None:
    """
    Draw borders only between cells.

    No border is drawn around the outside
    edge of the complete frame.
    """
    border = config.get(
        "cell_border",
        {}
    )

    width = border.get(
        "width",
        0,
    )

    if not isinstance(
        width,
        int,
    ):
        raise ValueError(
            "pack cell_border.width "
            "must be an integer"
        )

    if width <= 0:
        return

    color = border.get(
        "color",
        "black",
    )

    draw = ImageDraw.Draw(
        image
    )

    frame_width = image.width
    frame_height = image.height

    #
    # Draw only right and bottom edges.
    #
    # This avoids drawing the same internal
    # boundary from both adjacent cells and
    # naturally excludes the outer frame.
    #
    for cell in cells:
        x = cell["x"]
        y = cell["y"]

        right = (
            x
            + cell["width"]
        )

        bottom = (
            y
            + cell["height"]
        )

        if right < frame_width:
            draw.line(
                (
                    right,
                    y,
                    right,
                    bottom,
                ),
                fill=color,
                width=width,
            )

        if bottom < frame_height:
            draw.line(
                (
                    x,
                    bottom,
                    right,
                    bottom,
                ),
                fill=color,
                width=width,
            )


def compose_packed_frame(
    context: dict,
    photos: list[dict],
    assignment: dict,
    derived: dict,
    config: dict,
) -> Image.Image:
    template = get_assigned_template(
        derived,
        assignment,
    )

    cells = template[
        "cells"
    ]

    selected_photos = [
        photos[index]
        for index
        in assignment["photos"]
    ]

    if (
        len(selected_photos)
        != len(cells)
    ):
        raise ValueError(
            f"Packing assignment contains "
            f"{len(selected_photos)} photos "
            f"for {len(cells)} cells"
        )

    frame = derived[
        "frame"
    ]

    packed_image = Image.new(
        "RGB",
        (
            frame["width"],
            frame["height"],
        ),
    )

    fill_config = config.get(
        "fill",
        {}
    )

    for photo, cell in zip(
        selected_photos,
        cells,
    ):
        source_image = (
            get_pillow_image(
                context,
                photo,
            )
        )

        cell_image = fill_image(
            source_image,
            cell["width"],
            cell["height"],
            fill_config,
        )

        packed_image.paste(
            cell_image,
            (
                cell["x"],
                cell["y"],
            ),
        )

    draw_cell_borders(
        packed_image,
        cells,
        config,
    )

    return packed_image


def create_packed_photo(
    context: dict,
    photos: list[dict],
    assignment: dict,
    group: str,
    derived: dict,
    config: dict,
) -> dict:
    selected_photos = [
        photos[index]
        for index
        in assignment["photos"]
    ]

    base_photo = min(
        selected_photos,
        key=get_photo_datetime,
    )

    packed_photo = deepcopy(
        base_photo
    )

    packed_image = (
        compose_packed_frame(
            context,
            photos,
            assignment,
            derived,
            config,
        )
    )

    frame = derived[
        "frame"
    ]

    processing = (
        packed_photo.setdefault(
            "processing",
            {}
        )
    )

    processing["pack"] = {
        "packed": True,
        "group": group,
        "template": (
            assignment["template"]
        ),
        "cells": (
            assignment["cells"]
        ),
        "priority": (
            assignment["priority"]
        ),
        "photos": list(
            assignment["photos"]
        ),
        "width": (
            frame["width"]
        ),
        "height": (
            frame["height"]
        ),
        "ar": (
            frame["ar"]
        ),
    }

    set_pillow_image(
        context,
        packed_photo,
        packed_image,
    )

    return packed_photo


def compose_packed_photos(
    context: dict,
    photos: list[dict],
    assignments: dict,
    derived: dict,
    config: dict,
) -> list[dict]:
    packed_photos = []

    for (
        group,
        group_assignments,
    ) in assignments.items():
        for assignment in (
            group_assignments
        ):
            packed_photo = (
                create_packed_photo(
                    context,
                    photos,
                    assignment,
                    group,
                    derived,
                    config,
                )
            )

            packed_photos.append(
                packed_photo
            )

    packed_photos.sort(
        key=get_photo_datetime
    )

    return packed_photos

def find_layouts_file(
    config: dict,
) -> Path:
    frame = config["frame"]

    target_ar = (
        frame["width"]
        / frame["height"]
    )

    conf_directory = (
        Path(__file__)
        .resolve()
        .parent
        .parent
        / "conf"
    )

    matches = []

    for path in sorted(
        conf_directory.glob("*.yaml")
    ):
        if "layout" not in path.name.lower():
            continue

        with path.open(
            "r",
            encoding="utf-8",
        ) as file:
            data = yaml.safe_load(
                file
            )

        if not isinstance(
            data,
            dict,
        ):
            continue

        pack = data.get(
            "pack"
        )

        if not isinstance(
            pack,
            dict,
        ):
            continue

        aspect_ratio = pack.get(
            "aspect_ratio"
        )

        if not isinstance(
            aspect_ratio,
            (int, float),
        ):
            continue

        if abs(
            aspect_ratio
            - target_ar
        ) < 0.001:
            matches.append(
                path
            )

    if not matches:
        raise ValueError(
            "No layout YAML file matches "
            f"target frame aspect ratio "
            f"{target_ar:.4f}"
        )

    if len(matches) > 1:
        names = ", ".join(
            str(path.name)
            for path in matches
        )

        raise ValueError(
            "Multiple layout YAML files match "
            f"target frame aspect ratio "
            f"{target_ar:.4f}: "
            f"{names}"
        )

    return matches[0]

def process(
    context: dict,
    config: dict,
) -> None:
    validate_config(
        config
    )

    layouts_path = (
        find_layouts_file(
            config
        )
    )

    templates = load_templates(
        layouts_path
    )

    derived = derive_layouts(
        templates,
        config,
    )

    context["pack"] = {
        "layouts": derived,
        "layouts_file": str(
            layouts_path
        ),
        "grouping": config.get(
            "grouping",
            "monthly",
        ),
    }

    photos = context.get(
        "photos",
        []
    )

    groups = context.get(
        "groups"
    )

    if groups is None:
        groups = group_photos(
            photos,
            config.get(
                "grouping",
                "monthly",
            ),
        )

    classify_photos(
        context,
        groups,
        config,
    )

    context["pack"][
        "groups"
    ] = groups

    matches = (
        find_matching_templates(
            groups,
            derived,
            config,
        )
    )

    context["pack"][
        "matches"
    ] = matches

    photo_indices = {
        id(photo): index
        for index, photo
        in enumerate(
            photos
        )
    }

    assignments = (
        assign_templates(
            groups,
            derived,
            photo_indices,
            config,
        )
    )

    context["pack"][
        "assignments"
    ] = assignments

    packed_photos = (
        compose_packed_photos(
            context,
            photos,
            assignments,
            derived,
            config,
        )
    )

    context["photos"] = (
        packed_photos
    )

    if config.get(
        "report",
        False,
    ):
        print(
            f"\nLayout file: "
            f"{layouts_path.name}"
        )

        report_summary(
            derived
        )

        report_photo_groups(
            groups,
            matches,
            assignments,
            photo_indices,
        )