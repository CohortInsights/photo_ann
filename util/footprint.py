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

def intersect_rectangles(*rectangles: dict) -> dict:
    if not rectangles:
        raise ValueError("No rectangles provided")
    left = max(r["x"] for r in rectangles)
    top = max(r["y"] for r in rectangles)
    right = min(r["x"] + r["width"] for r in rectangles)
    bottom = min(r["y"] + r["height"] for r in rectangles)
    return {"x": left, "y": top, "width": max(0.0, right-left),
            "height": max(0.0, bottom-top)}


def calculate_effective_footprint(geometry: dict) -> dict:
    return intersect_rectangles(geometry["edited_footprint"],
                                geometry["source_extent"])


def calculate_bounds(rectangles: list[dict]) -> dict:
    valid = [r for r in rectangles if r["width"] > 0 and r["height"] > 0]
    if not valid:
        raise ValueError("No edited footprints intersect their source images")
    x = min(r["x"] for r in valid)
    y = min(r["y"] for r in valid)
    return {"x": x, "y": y,
            "width": max(r["x"] + r["width"] for r in valid) - x,
            "height": max(r["y"] + r["height"] for r in valid) - y}


def calculate_coverage(footprints: list[dict], frame: dict) -> dict:
    width, height = frame["width"], frame["height"]
    x, y = frame.get("x", 0.0), frame.get("y", 0.0)
    target = {"x": x, "y": y, "width": width, "height": height}
    rectangles = [intersect_rectangles(r, target) for r in footprints]
    rectangles = [r for r in rectangles if r["width"] > 0 and r["height"] > 0]
    xs, ys = {x, x + width}, {y, y + height}
    for r in rectangles:
        xs.update((r["x"], r["x"] + r["width"]))
        ys.update((r["y"], r["y"] + r["height"]))
    xs, ys = sorted(xs), sorted(ys)
    uncovered = single = overlapping = 0.0
    maximum_overlap = 0
    for x0, x1 in zip(xs, xs[1:]):
        for y0, y1 in zip(ys, ys[1:]):
            x, y = (x0+x1)/2, (y0+y1)/2
            area = (x1-x0)*(y1-y0)
            count = sum(r["x"] <= x < r["x"]+r["width"] and
                        r["y"] <= y < r["y"]+r["height"] for r in rectangles)
            maximum_overlap = max(maximum_overlap, count)
            if count == 0:
                uncovered += area
            elif count == 1:
                single += area
            else:
                overlapping += area
    total = width*height
    return {"total_area": total, "uncovered_area": uncovered,
            "single_area": single, "overlapping_area": overlapping,
            "uncovered_fraction": uncovered/total, "single_fraction": single/total,
            "overlapping_fraction": overlapping/total, "maximum_overlap": maximum_overlap}


def calculate_placement(geometry: dict, pdf_scale: float) -> dict:
    """Anchor selected content independently of its source selection position.

    Normalize small annotation size variations to the initial cell dimensions.
    Genuine resizing retains the effective selection dimensions.
    """
    cell = geometry["cell"]
    selected = geometry["effective_footprint"]
    edited = geometry["edited_footprint"]
    tolerance = 2.01 / pdf_scale
    unchanged = all(abs(edited[k] - cell[k]) <= tolerance
                    and abs(selected[k] - cell[k]) <= tolerance
                    for k in ("width", "height"))
    if selected["width"] <= 0 or selected["height"] <= 0:
        return dict(x=cell["x"], y=cell["y"], width=0, height=0)
    return dict(x=cell["x"], y=cell["y"],
                width=cell["width"] if unchanged else selected["width"],
                height=cell["height"] if unchanged else selected["height"])


def calculate_key_frames(geometry: dict, parameters: dict) -> list[dict]:
    """Generate composition-space keyframes using the unchanged baseline mapping.

    Parameters have already been validated and broadcast by resolve_key_frames.
    """
    source = geometry["source"]
    baseline = geometry["footprint"]
    transform = geometry["transform"]
    width, height = source["width"], source["height"]
    base_width, base_height = baseline["width"], baseline["height"]

    # Determine the initial cropping orientation once. Equal AR is horizontal.
    # Tolerance prevents round-off from changing the equal-AR convention.
    vertical_crop = (height - base_height) > 1e-9 * height

    result = []
    for cropped, uncropped, scale in zip(
        parameters["cropped_positions"],
        parameters["uncropped_positions"],
        parameters["scale"],
    ):
        px, py = (uncropped, cropped) if vertical_crop else (cropped, uncropped)
        w, h = base_width * scale, base_height * scale
        x, y = px * (width - w), py * (height - h)

        # Preserve the baseline cell exactly for the default keyframe.
        if scale == 1.0 and cropped == uncropped == 0.5:
            rectangle = dict(geometry["cell"])
        else:
            s = transform["scale"]
            rectangle = {
                "x": x * s + transform["translate_x"],
                "y": y * s + transform["translate_y"],
                "width": w * s,
                "height": h * s,
            }
        result.append(rectangle)
    return result
