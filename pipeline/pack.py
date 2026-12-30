from copy import deepcopy

from PIL import Image

from util.time_group import group_photos
from util.border import draw_cell_borders
from util.fill import fill_image
from util.image import (
    get_photo_datetime,
    get_pillow_image,
    set_pillow_image,
)
from util.packing import (
    AR_TYPES,
    AR_WEIGHTS,
    validate_config,
    photo_matches_cell,
    match_photos_to_template,
    classify_photos,
    report_photo_groups,
    get_template_requirements,
    get_templates_by_priority,
    find_matching_templates,
    classify_aspect_ratio,
    load_templates,
    derive_cell,
    derive_templates,
    derive_layouts,
    report_summary,
    assign_templates,
    get_assigned_template,
    find_layouts_file,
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
