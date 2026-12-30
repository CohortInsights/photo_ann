def calculate_footprint(
    source_width: int,
    source_height: int,
    cell: dict,
) -> dict:
    """
    Calculate the largest centered source
    footprint matching the assigned cell.

    Establish a uniform source-to-composition
    coordinate transformation.

    All geometry is retained at floating-point
    precision.
    """

    cell_x = cell["x"]
    cell_y = cell["y"]
    cell_width = cell["width"]
    cell_height = cell["height"]

    if source_width <= 0 or source_height <= 0:
        raise ValueError(
            "Invalid source dimensions"
        )

    if cell_width <= 0 or cell_height <= 0:
        raise ValueError(
            "Invalid cell dimensions"
        )

    target_ar = cell_width / cell_height

    footprint_width = min(
        source_width,
        source_height * target_ar,
    )

    footprint_height = min(
        source_height,
        source_width / target_ar,
    )

    footprint_x = (
        source_width - footprint_width
    ) / 2

    footprint_y = (
        source_height - footprint_height
    ) / 2

    scale = (
        cell_width / footprint_width
    )

    translate_x = (
        cell_x - scale * footprint_x
    )

    translate_y = (
        cell_y - scale * footprint_y
    )

    return {
        "source": {
            "width": source_width,
            "height": source_height,
        },
        "cell": {
            "x": cell_x,
            "y": cell_y,
            "width": cell_width,
            "height": cell_height,
        },
        "footprint": {
            "x": footprint_x,
            "y": footprint_y,
            "width": footprint_width,
            "height": footprint_height,
        },
        "transform": {
            "scale": scale,
            "translate_x": translate_x,
            "translate_y": translate_y,
        },
        "source_extent": {
            "x": translate_x,
            "y": translate_y,
            "width": source_width * scale,
            "height": source_height * scale,
        },
    }