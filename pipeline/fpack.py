from pathlib import Path
from copy import deepcopy
from functools import partial
from util.footprint_render import render_composition
from util.image import get_photo_datetime

from util.time_group import group_photos
from util.image import get_photo_dimensions

from util.footprint import (
    calculate_footprint,
    calculate_key_frames,
    calculate_coverage,
    calculate_bounds,
    calculate_placement,
    calculate_effective_footprint,
)

from util.footprint_manifest import initialize_manifest, resolve_key_frames

from util.footprint_pdf import (
    generate_footprint_pdfs,
    read_footprint_pdf,
)

from util.packing import (
    validate_config,
    find_layouts_file,
    load_templates,
    derive_layouts,
    classify_photos,
    is_explicit_group,
    select_best_template,
    assign_templates,
    get_assigned_template,
)


def assign_explicit_group(
    group_photos: list[dict],
    aspect_ratios: dict,
    derived: dict,
    photo_indices: dict,
) -> list[dict]:

    count = len(group_photos)

    candidates = derived["templates"].get(
        count,
        [],
    )

    ratios = [
        aspect_ratios[photo_indices[id(photo)]]
        for photo in group_photos
    ]

    result = select_best_template(
        ratios,
        candidates,
    )

    if result is None:
        return []

    template, order = result

    return [
        {
            "cells": count,
            "template": template["name"],
            "priority": template["priority"],
            "photos": [
                photo_indices[id(group_photos[index])]
                for index in order
            ],
        }
    ]


def report_assignments(
    context: dict,
) -> None:

    fpack = context["fpack"]

    derived = fpack["layouts"]
    groups = fpack["groups"]
    assignments = fpack["assignments"]
    methods = fpack["methods"]
    aspect_ratios = fpack["aspect_ratios"]

    photos = context["photos"]
    frame = derived["frame"]

    print("\nFootprint packing:")

    print(
        f"  Layout file: "
        f"{Path(fpack['layouts_file']).name}"
    )

    print(
        f"  Frame: "
        f"{frame['width']} x {frame['height']}"
    )

    print(f"  Photos: {len(photos)}")
    print(f"  Groups: {len(groups)}")

    print("\nFootprint template assignments:")

    for group, group_assignments in assignments.items():

        print(f"\n  Group: {group}")
        print(f"    Photos: {len(groups[group])}")
        print(f"    Method: {methods[group]}")

        if methods[group] == "aspect-ratio optimization":
            candidates = derived["templates"].get(
                len(groups[group]),
                [],
            )

            print(
                f"    Candidate templates: "
                f"{len(candidates)}"
            )

        if not group_assignments:
            print(
                "    WARNING: No compatible "
                "template found"
            )
            continue

        for assignment in group_assignments:

            template = get_assigned_template(
                derived,
                assignment,
            )

            cells = template["cells"]
            indices = assignment["photos"]

            cell_ratios = [
                cell["width"] / cell["height"]
                for cell in cells
            ]

            photo_ratios = [
                aspect_ratios[index]
                for index in indices
            ]

            error = sum(
                (photo_ar - cell_ar) ** 2
                for photo_ar, cell_ar in zip(
                    photo_ratios,
                    cell_ratios,
                )
            ) / len(cells)

            print(
                f"\n    Template: "
                f"{template['name']}"
            )

            print(
                f"    Mean squared AR error: "
                f"{error:.6f}"
            )

            print(
                f"    {'Cell':>4} "
                f"{'Index':>5} "
                f"{'Photo':<30} "
                f"{'Photo AR':>9} "
                f"{'Cell AR':>9}"
            )

            for cell_index, photo_index in enumerate(
                indices
            ):

                photo = photos[photo_index]

                source_path = photo.get(
                    "source",
                    {},
                ).get(
                    "original_image_path",
                    "",
                )

                filename = (
                    Path(source_path).name
                    if source_path
                    else str(photo_index)
                )

                print(
                    f"    {cell_index:>4} "
                    f"{photo_index:>5} "
                    f"{filename:<30} "
                    f"{photo_ratios[cell_index]:>9.4f} "
                    f"{cell_ratios[cell_index]:>9.4f}"
                )

    assigned_indices = [
        index
        for group_assignments in assignments.values()
        for assignment in group_assignments
        for index in assignment["photos"]
    ]

    assigned_count = len(set(assigned_indices))

    composition_count = sum(
        len(group_assignments)
        for group_assignments in assignments.values()
    )

    print("\nFootprint packing summary:")

    print(f"  Input photos:       {len(photos)}")
    print(f"  Assigned photos:    {assigned_count}")
    print(f"  Compositions:       {composition_count}")

    print(
        f"  Unassigned photos:  "
        f"{len(photos) - assigned_count}"
    )

    print(
        f"  Duplicate assignments: "
        f"{len(assigned_indices) - assigned_count}"
    )

def calculate_footprints(
    context: dict,
) -> None:

    fpack = context["fpack"]

    derived = fpack["layouts"]
    assignments = fpack["assignments"]
    source_dimensions = fpack["source_dimensions"]

    for group_assignments in assignments.values():

        for assignment in group_assignments:

            template = get_assigned_template(
                derived,
                assignment,
            )

            footprints = []

            for cell, photo_index in zip(
                template["cells"],
                assignment["photos"],
            ):

                width, height = (
                    source_dimensions[photo_index]
                )

                geometry = calculate_footprint(
                    width,
                    height,
                    cell,
                )

                geometry["photo_index"] = (
                    photo_index
                )

                footprints.append(geometry)

            assignment["footprints"] = footprints

def prepare_key_frames(context: dict, config: dict) -> None:
    """Initialize the manifest and calculate keyframes for missing PDFs."""
    fpack = context["fpack"]
    photos = context["photos"]
    output_directory = Path(config["output_directory"])
    manifest = initialize_manifest(context, config, output_directory)
    fpack["manifest"] = manifest
    for assignments in fpack["assignments"].values():
        for assignment in assignments:
            identifier = assignment["composition_id"]
            if (output_directory / f"{identifier}.pdf").exists():
                continue
            entry = manifest["compositions"][identifier]
            for geometry in assignment["footprints"]:
                photo = photos[geometry["photo_index"]]
                filename = Path(photo["source"]["original_image_path"]).name
                parameters = resolve_key_frames(entry, filename)
                geometry["key_frames"] = calculate_key_frames(geometry, parameters)


def report_footprints(
    context: dict,
) -> None:

    fpack = context["fpack"]
    photos = context["photos"]

    print("\nInitial footprint geometry:")

    composition_index = 0

    for group, group_assignments in (
        fpack["assignments"].items()
    ):

        for assignment in group_assignments:

            composition_index += 1

            print(
                f"\n  Composition "
                f"{composition_index}: "
                f"{assignment['template']}"
            )

            print(f"    Group: {group}")

            for geometry in assignment["footprints"]:

                photo_index = geometry["photo_index"]

                photo = photos[photo_index]

                filename = Path(
                    photo["source"][
                        "original_image_path"
                    ]
                ).name

                source = geometry["source"]
                cell = geometry["cell"]
                footprint = geometry["footprint"]
                transform = geometry["transform"]
                extent = geometry["source_extent"]

                retained_fraction = (
                    footprint["width"]
                    * footprint["height"]
                    / (
                        source["width"]
                        * source["height"]
                    )
                )

                print(
                    f"\n    Photo {photo_index}: "
                    f"{filename}"
                )

                print(
                    f"      Source: "
                    f"{source['width']} x "
                    f"{source['height']}"
                )

                print(
                    f"      Cell: "
                    f"x={cell['x']}, "
                    f"y={cell['y']}, "
                    f"w={cell['width']}, "
                    f"h={cell['height']}"
                )

                print(
                    f"      Footprint: "
                    f"x={footprint['x']:.2f}, "
                    f"y={footprint['y']:.2f}, "
                    f"w={footprint['width']:.2f}, "
                    f"h={footprint['height']:.2f}"
                )

                print(
                    f"      Retained area: "
                    f"{retained_fraction:.2%}"
                )

                print(
                    f"      Scale: "
                    f"{transform['scale']:.6f}"
                )

                print(
                    f"      Translation: "
                    f"({transform['translate_x']:.2f}, "
                    f"{transform['translate_y']:.2f})"
                )

                print(
                    f"      Source extent: "
                    f"x={extent['x']:.2f}, "
                    f"y={extent['y']:.2f}, "
                    f"w={extent['width']:.2f}, "
                    f"h={extent['height']:.2f}"
                )

def read_footprint_compositions(context: dict) -> None:
    fpack = context["fpack"]
    compositions = []

    for filename in fpack["pdf_files"]:
        path = Path(filename)
        composition = read_footprint_pdf(path)
        effective = []

        for geometry in composition["footprints"]:
            # Select the middle available keyframe independently for each image.
            # For an even count, integer division selects the later middle.
            key_frames = geometry["key_frames"]
            selected = key_frames[len(key_frames) // 2]
            geometry["selected_key_frame_index"] = selected["index"]
            geometry["edited_footprint"] = dict(selected["edited_footprint"])

            # Keep the complete ordered sequence for downstream consumers.
            # The existing renderer uses only the selected static geometry.
            rectangle = calculate_effective_footprint(
                geometry,
            )

            geometry["effective_footprint"] = rectangle
            placement = calculate_placement(
                geometry, composition["composition_to_pdf"]["scale"],
            )
            geometry["placement"] = placement
            effective.append(placement)

        composition["bounds"] = calculate_bounds(effective)
        composition["coverage"] = calculate_coverage(
            effective, composition["bounds"],
        )

        composition["pdf_path"] = str(path)
        compositions.append(composition)

    fpack["edited_compositions"] = compositions

def report_edited_footprints(
    context: dict,
) -> None:

    compositions = context["fpack"][
        "edited_compositions"
    ]

    print("\nEdited footprint compositions:")

    for index, composition in enumerate(
        compositions,
        start=1,
    ):

        filename = Path(
            composition["pdf_path"]
        ).name

        print(
            f"\n  Composition {index}: "
            f"{filename}"
        )

        for geometry in composition["footprints"]:

            name = Path(
                geometry["original_image_path"]
            ).name

            initial = geometry["cell"]

            edited = geometry["edited_footprint"]

            effective = geometry[
                "effective_footprint"
            ]

            dx = edited["x"] - initial["x"]
            dy = edited["y"] - initial["y"]

            dw = (
                edited["width"]
                - initial["width"]
            )

            dh = (
                edited["height"]
                - initial["height"]
            )

            print(f"\n    Photo: {name}")
            print(
                f"      Keyframes: {len(geometry['key_frames'])}, "
                f"selected index: {geometry['selected_key_frame_index']}"
            )

            print(
                f"      Translation: "
                f"dx={dx:.2f}, dy={dy:.2f}"
            )

            print(
                f"      Resize: "
                f"dw={dw:.2f}, dh={dh:.2f}"
            )

            print(
                f"      Edited footprint: "
                f"x={edited['x']:.2f}, "
                f"y={edited['y']:.2f}, "
                f"w={edited['width']:.2f}, "
                f"h={edited['height']:.2f}"
            )

            print(
                f"      Effective footprint: "
                f"x={effective['x']:.2f}, "
                f"y={effective['y']:.2f}, "
                f"w={effective['width']:.2f}, "
                f"h={effective['height']:.2f}"
            )

        coverage = composition["coverage"]

        print("\n    Coverage:")

        print(
            f"      Single: "
            f"{coverage['single_fraction']:.2%}"
        )

        print(
            f"      Overlapping: "
            f"{coverage['overlapping_fraction']:.2%}"
        )

        print(
            f"      Uncovered: "
            f"{coverage['uncovered_fraction']:.2%}"
        )

        print(
            f"      Maximum overlap: "
            f"{coverage['maximum_overlap']}"
        )

    print(
        f"\n  Compositions read: "
        f"{len(compositions)}"
    )

def get_keyframe_data(
    composition: dict,
    manifest_entry: dict,
    config: dict,
) -> dict:
    """Return geometry for one clip without loading full-resolution pixels.

    The consumer receives source-coordinate keyframes and fixed layout cells.
    PDF coordinate transforms and manifest inheritance stay inside fpack.
    """
    images = manifest_entry.get("images", {})
    cells = []

    for geometry in composition["footprints"]:
        transform = geometry["transform"]
        s = transform["scale"]
        tx = transform["translate_x"]
        ty = transform["translate_y"]
        source_path = geometry["original_image_path"]
        filename = Path(source_path).name
        override = images.get(filename, {})

        key_frames = []
        for key_frame in geometry["key_frames"]:
            rectangle = key_frame["edited_footprint"]
            key_frames.append({
                "index": key_frame["index"],
                "x": (rectangle["x"] - tx) / s,
                "y": (rectangle["y"] - ty) / s,
                "width": rectangle["width"] / s,
                "height": rectangle["height"] / s,
            })

        cells.append({
            "source_path": source_path,
            "source": dict(geometry["source"]),
            "destination": dict(geometry["cell"]),
            "key_frames": key_frames,
            # PDF centerlines can differ from the initial rectangle by
            # approximately two PDF points. Carry that numerical tolerance
            # in source pixels, not the PDF coordinate mapping itself.
            "geometry_tolerance": (
                2.01 / composition["composition_to_pdf"]["scale"] / s
            ),
            "interval_weights": deepcopy(override.get(
                "interval_weights", manifest_entry.get("interval_weights")
            )),
        })

    return {
        "composition_id": Path(composition["pdf_path"]).stem,
        "frame": dict(composition["frame"]),
        "clip_duration": manifest_entry.get("clip_duration"),
        "background": config.get("background", "black"),
        "fill": deepcopy(config.get("fill", {})),
        "border_width": config.get("border_width", 0),
        "cells": cells,
    }


def prepare_edited_compositions(context: dict, config: dict) -> None:
    fpack = context["fpack"]
    by_path = {str(photo["source"]["original_image_path"]): photo
               for photo in context["photos"]}
    prepared = []
    for composition in fpack["edited_compositions"]:
        members = [by_path[g["original_image_path"]]
                   for g in composition["footprints"]]
        photo = deepcopy(min(members, key=get_photo_datetime))
        frame = fpack["layouts"]["frame"]
        photo.setdefault("processing", {})["fpack"] = {
            "packed": True,
            "template": composition["template"],
            "cells": len(members),
            "width": frame["width"],
            "height": frame["height"],
            "ar": frame["width"] / frame["height"],
            "pdf_path": composition["pdf_path"],
            "coverage": composition["coverage"],
            "bounds": composition["bounds"],
        }
        photo["render_callback"] = partial(
            render_composition, composition,
            config.get("background", "black"),
            target_frame=frame,
            fill_config=config.get("fill", {}),
            border_width=config.get("border_width", 0),
        )
        composition_id = Path(composition["pdf_path"]).stem
        manifest_entry = (
            fpack.get("manifest", {}).get("compositions", {}).get(
                composition_id, {}
            )
        )
        photo["keyframe_data_callback"] = partial(
            get_keyframe_data, composition, manifest_entry, config
        )
        prepared.append(photo)
    prepared.sort(key=get_photo_datetime)
    context["photos"] = prepared
    print(f"Compositions prepared for rendering: {len(prepared)}")


def process(
    context: dict,
    config: dict,
) -> None:

    validate_config(config)

    layouts_path = find_layouts_file(
        config
    )

    templates = load_templates(
        layouts_path
    )

    derived = derive_layouts(
        templates,
        config,
    )

    photos = context.get(
        "photos",
        [],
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

    photo_indices = {
        id(photo): index
        for index, photo in enumerate(photos)
    }

    source_dimensions = {}
    aspect_ratios = {}

    for index, photo in enumerate(photos):

        width, height = get_photo_dimensions(
            context,
            photo,
            original=True,
        )

        source_dimensions[index] = (
            width,
            height,
        )

        aspect_ratios[index] = width / height

    assignments = {}
    methods = {}

    for group, members in groups.items():

        explicit = (
            isinstance(group, tuple)
            and is_explicit_group(group)
        )

        if explicit:

            methods[group] = (
                "aspect-ratio optimization"
            )

            assignments[group] = assign_explicit_group(
                members,
                aspect_ratios,
                derived,
                photo_indices,
            )

        else:

            methods[group] = (
                "conventional packing"
            )

            single_group = {
                group: members
            }

            classify_photos(
                context,
                single_group,
                config,
            )

            result = assign_templates(
                single_group,
                derived,
                photo_indices,
                config,
            )

            assignments[group] = result[group]

    context["fpack"] = {
        "layouts": derived,
        "layouts_file": str(layouts_path),
        "groups": groups,
        "assignments": assignments,
        "methods": methods,
        "aspect_ratios": aspect_ratios,
        "source_dimensions": source_dimensions,
    }

    calculate_footprints(context)

    if config.get("report", False):
        report_assignments(context)
        report_footprints(context)

    prepare_key_frames(context, config)

    generate_footprint_pdfs(
        context,
        Path(config["output_directory"]),
    )

    read_footprint_compositions(context)

    if config.get("report", False):
        report_edited_footprints(context)

    # Attach the deferred still-rendering callback for each composition.
    # Full-resolution rendering occurs only when a consumer requests it.
    prepare_edited_compositions(context, config)
