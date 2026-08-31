from PIL import Image, ImageDraw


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
