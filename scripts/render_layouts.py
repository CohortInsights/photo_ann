import argparse
from pathlib import Path

import yaml
from PIL import Image, ImageDraw, ImageFont


#
# These must match the AR classifications used by pack.py.
#
EXTREME_PORTRAIT_MAX = 0.5
PORTRAIT_MAX = 0.8
LANDSCAPE_MIN = 1.2
EXTREME_LANDSCAPE_MIN = 2.0


#
# Rendering geometry.
#
LAYOUT_WIDTH = 800

PAGE_TITLE_HEIGHT = 80
TEMPLATE_TITLE_HEIGHT = 70

LAYOUT_GAP_X = 60
LAYOUT_GAP_Y = 80
PAGE_MARGIN = 60

#
# Maximum of six layouts per PNG.
#
PAGE_COLUMNS = 3
PAGE_ROWS = 2
LAYOUTS_PER_PAGE = (
    PAGE_COLUMNS
    * PAGE_ROWS
)

CELL_BORDER_WIDTH = 4
FRAME_BORDER_WIDTH = 5

#
# Crosshatch appearance for unused portions
# of a layout frame.
#
HATCH_SPACING = 18
HATCH_WIDTH = 2


def classify_ar(
    aspect_ratio: float,
) -> str:
    if aspect_ratio <= EXTREME_PORTRAIT_MAX:
        return "EP"

    if aspect_ratio <= PORTRAIT_MAX:
        return "P"

    if aspect_ratio < LANDSCAPE_MIN:
        return "B"

    if aspect_ratio < EXTREME_LANDSCAPE_MIN:
        return "L"

    return "EL"


def aspect_ratio_label(
    aspect_ratio: float,
) -> str:
    known_ratios = [
        (4 / 3, "4x3"),
        (16 / 9, "16x9"),
        (3 / 2, "3x2"),
        (1.0, "1x1"),
    ]

    for value, label in known_ratios:
        if abs(
            aspect_ratio - value
        ) < 0.01:
            return label

    return (
        f"{aspect_ratio:.3f}"
        .replace(".", "_")
    )


def aspect_ratio_display(
    aspect_ratio: float,
) -> str:
    label = aspect_ratio_label(
        aspect_ratio
    )

    if "x" in label:
        return label.replace(
            "x",
            ":",
        )

    return (
        f"{aspect_ratio:.3f}"
    )


def get_font(
    size: int,
    bold: bool = False,
) -> ImageFont.ImageFont:
    candidates = []

    if bold:
        candidates.extend(
            [
                "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
                "/System/Library/Fonts/Helvetica.ttc",
            ]
        )
    else:
        candidates.extend(
            [
                "/System/Library/Fonts/Supplemental/Arial.ttf",
                "/System/Library/Fonts/Helvetica.ttc",
            ]
        )

    for candidate in candidates:
        path = Path(candidate)

        if path.exists():
            try:
                return ImageFont.truetype(
                    str(path),
                    size,
                )
            except OSError:
                pass

    return ImageFont.load_default()


def draw_centered_text(
    draw: ImageDraw.ImageDraw,
    center_x: float,
    center_y: float,
    text: str,
    font: ImageFont.ImageFont,
    fill: str = "black",
) -> None:
    bounds = draw.textbbox(
        (0, 0),
        text,
        font=font,
    )

    width = (
        bounds[2]
        - bounds[0]
    )

    height = (
        bounds[3]
        - bounds[1]
    )

    x = (
        center_x
        - width / 2
    )

    y = (
        center_y
        - height / 2
    )

    draw.text(
        (
            x,
            y,
        ),
        text,
        font=font,
        fill=fill,
    )


def build_occupied_mask(
    template: dict,
    layout_width: int,
    layout_height: int,
) -> Image.Image:
    mask = Image.new(
        "L",
        (
            layout_width,
            layout_height,
        ),
        0,
    )

    draw = ImageDraw.Draw(
        mask
    )

    for cell in template["cells"]:
        x0 = round(
            cell["x"]
            * layout_width
        )

        y0 = round(
            cell["y"]
            * layout_height
        )

        x1 = round(
            (
                cell["x"]
                + cell["width"]
            )
            * layout_width
        )

        y1 = round(
            (
                cell["y"]
                + cell["height"]
            )
            * layout_height
        )

        draw.rectangle(
            [
                x0,
                y0,
                x1,
                y1,
            ],
            fill=255,
        )

    return mask


def draw_unused_hatching(
    image: Image.Image,
    template: dict,
    frame_x: int,
    frame_y: int,
    layout_width: int,
    layout_height: int,
) -> None:
    occupied_mask = build_occupied_mask(
        template=template,
        layout_width=layout_width,
        layout_height=layout_height,
    )

    unused_mask = Image.eval(
        occupied_mask,
        lambda value: 255 - value,
    )

    hatch_layer = Image.new(
        "RGB",
        (
            layout_width,
            layout_height,
        ),
        "white",
    )

    hatch_draw = ImageDraw.Draw(
        hatch_layer
    )

    #
    # First diagonal direction.
    #
    for offset in range(
        -layout_height,
        layout_width + layout_height,
        HATCH_SPACING,
    ):
        hatch_draw.line(
            [
                (
                    offset,
                    layout_height,
                ),
                (
                    offset + layout_height,
                    0,
                ),
            ],
            fill="gray",
            width=HATCH_WIDTH,
        )

    #
    # Second diagonal direction to make a true
    # crosshatch.
    #
    for offset in range(
        -layout_height,
        layout_width + layout_height,
        HATCH_SPACING,
    ):
        hatch_draw.line(
            [
                (
                    offset,
                    0,
                ),
                (
                    offset + layout_height,
                    layout_height,
                ),
            ],
            fill="gray",
            width=HATCH_WIDTH,
        )

    image.paste(
        hatch_layer,
        (
            frame_x,
            frame_y,
        ),
        unused_mask,
    )


def render_template(
    image: Image.Image,
    template: dict,
    frame_aspect_ratio: float,
    origin_x: int,
    origin_y: int,
    layout_width: int,
    layout_height: int,
) -> None:
    title_font = get_font(
        28,
        bold=True,
    )

    type_font = get_font(
        34,
        bold=True,
    )

    ratio_font = get_font(
        24,
    )

    draw = ImageDraw.Draw(
        image
    )

    #
    # Template name.
    #
    draw_centered_text(
        draw=draw,
        center_x=(
            origin_x
            + layout_width / 2
        ),
        center_y=(
            origin_y
            + TEMPLATE_TITLE_HEIGHT / 2
        ),
        text=template["name"],
        font=title_font,
    )

    frame_x = origin_x

    frame_y = (
        origin_y
        + TEMPLATE_TITLE_HEIGHT
    )

    #
    # Draw unused regions before cells so the cells
    # remain clean white.
    #
    draw_unused_hatching(
        image=image,
        template=template,
        frame_x=frame_x,
        frame_y=frame_y,
        layout_width=layout_width,
        layout_height=layout_height,
    )

    draw = ImageDraw.Draw(
        image
    )

    #
    # Outer frame.
    #
    draw.rectangle(
        [
            frame_x,
            frame_y,
            frame_x + layout_width,
            frame_y + layout_height,
        ],
        outline="black",
        width=FRAME_BORDER_WIDTH,
    )

    for cell in template["cells"]:
        cell_x = (
            frame_x
            + round(
                cell["x"]
                * layout_width
            )
        )

        cell_y = (
            frame_y
            + round(
                cell["y"]
                * layout_height
            )
        )

        cell_width = round(
            cell["width"]
            * layout_width
        )

        cell_height = round(
            cell["height"]
            * layout_height
        )

        cell_aspect_ratio = (
            cell["width"]
            * frame_aspect_ratio
            / cell["height"]
        )

        ar_type = classify_ar(
            cell_aspect_ratio
        )

        #
        # Fill occupied cells white so any nearby
        # hatch pixels are completely hidden.
        #
        draw.rectangle(
            [
                cell_x,
                cell_y,
                cell_x + cell_width,
                cell_y + cell_height,
            ],
            fill="white",
            outline="black",
            width=CELL_BORDER_WIDTH,
        )

        center_x = (
            cell_x
            + cell_width / 2
        )

        center_y = (
            cell_y
            + cell_height / 2
        )

        draw_centered_text(
            draw=draw,
            center_x=center_x,
            center_y=(
                center_y
                - 20
            ),
            text=ar_type,
            font=type_font,
        )

        draw_centered_text(
            draw=draw,
            center_x=center_x,
            center_y=(
                center_y
                + 22
            ),
            text=f"{cell_aspect_ratio:.3f}",
            font=ratio_font,
        )


def render_page(
    cell_count: int,
    templates: list[dict],
    frame_aspect_ratio: float,
    output_directory: Path,
    page_number: int,
    total_pages: int,
) -> Path:
    layout_height = round(
        LAYOUT_WIDTH
        / frame_aspect_ratio
    )

    panel_width = LAYOUT_WIDTH

    panel_height = (
        TEMPLATE_TITLE_HEIGHT
        + layout_height
    )

    page_width = (
        PAGE_MARGIN * 2
        + PAGE_COLUMNS
        * panel_width
        + (
            PAGE_COLUMNS - 1
        )
        * LAYOUT_GAP_X
    )

    page_height = (
        PAGE_MARGIN * 2
        + PAGE_TITLE_HEIGHT
        + PAGE_ROWS
        * panel_height
        + (
            PAGE_ROWS - 1
        )
        * LAYOUT_GAP_Y
    )

    image = Image.new(
        "RGB",
        (
            page_width,
            page_height,
        ),
        "white",
    )

    draw = ImageDraw.Draw(
        image
    )

    page_title_font = get_font(
        40,
        bold=True,
    )

    ar_display = aspect_ratio_display(
        frame_aspect_ratio
    )

    page_title = (
        f"n={cell_count}"
        f"   •   Target AR {ar_display}"
    )

    if total_pages > 1:
        page_title += (
            f"   •   Page "
            f"{page_number}/{total_pages}"
        )

    draw_centered_text(
        draw=draw,
        center_x=page_width / 2,
        center_y=(
            PAGE_MARGIN
            + PAGE_TITLE_HEIGHT / 2
        ),
        text=page_title,
        font=page_title_font,
    )

    #
    # A page contains no more than six layouts.
    #
    for index, template in enumerate(
        templates
    ):
        row = (
            index
            // PAGE_COLUMNS
        )

        column = (
            index
            % PAGE_COLUMNS
        )

        origin_x = (
            PAGE_MARGIN
            + column
            * (
                panel_width
                + LAYOUT_GAP_X
            )
        )

        origin_y = (
            PAGE_MARGIN
            + PAGE_TITLE_HEIGHT
            + row
            * (
                panel_height
                + LAYOUT_GAP_Y
            )
        )

        render_template(
            image=image,
            template=template,
            frame_aspect_ratio=frame_aspect_ratio,
            origin_x=origin_x,
            origin_y=origin_y,
            layout_width=LAYOUT_WIDTH,
            layout_height=layout_height,
        )

    ar_label = aspect_ratio_label(
        frame_aspect_ratio
    )

    if total_pages == 1:
        filename = (
            f"layouts_"
            f"{cell_count}_"
            f"{ar_label}.png"
        )
    else:
        filename = (
            f"layouts_"
            f"{cell_count}_"
            f"{ar_label}_"
            f"page_{page_number}.png"
        )

    output_path = (
        output_directory
        / filename
    )

    image.save(
        output_path
    )

    return output_path


def render_group(
    cell_count: int,
    templates: list[dict],
    frame_aspect_ratio: float,
    output_directory: Path,
) -> list[Path]:
    total_pages = (
        len(templates)
        + LAYOUTS_PER_PAGE - 1
    ) // LAYOUTS_PER_PAGE

    output_paths = []

    for page_index in range(
        total_pages
    ):
        start = (
            page_index
            * LAYOUTS_PER_PAGE
        )

        end = (
            start
            + LAYOUTS_PER_PAGE
        )

        page_templates = templates[
            start:end
        ]

        output_path = render_page(
            cell_count=cell_count,
            templates=page_templates,
            frame_aspect_ratio=frame_aspect_ratio,
            output_directory=output_directory,
            page_number=page_index + 1,
            total_pages=total_pages,
        )

        output_paths.append(
            output_path
        )

    return output_paths


def load_layouts(
    input_path: Path,
) -> tuple[float, dict]:
    with input_path.open(
        "r",
        encoding="utf-8",
    ) as file:
        config = yaml.safe_load(
            file
        )

    pack = config.get(
        "pack"
    )

    if not pack:
        raise ValueError(
            "Input file does not contain 'pack'."
        )

    aspect_ratio = pack.get(
        "aspect_ratio"
    )

    if aspect_ratio is None:
        raise ValueError(
            "Input file does not contain "
            "'pack.aspect_ratio'."
        )

    templates = pack.get(
        "templates"
    )

    if not templates:
        raise ValueError(
            "Input file does not contain "
            "'pack.templates'."
        )

    return (
        float(aspect_ratio),
        templates,
    )


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Render packing layout templates "
            "as PNG contact sheets."
        )
    )

    parser.add_argument(
        "--input",
        required=True,
        type=Path,
        help=(
            "Path to layouts YAML file."
        ),
    )

    parser.add_argument(
        "--output",
        type=Path,
        default=Path(
            "rendered_layouts"
        ),
        help=(
            "Output directory. "
            "Default: rendered_layouts"
        ),
    )

    return parser.parse_args()


def main() -> None:
    args = parse_arguments()

    if not args.input.exists():
        raise FileNotFoundError(
            f"Layout file not found: "
            f"{args.input}"
        )

    (
        frame_aspect_ratio,
        templates,
    ) = load_layouts(
        args.input
    )

    args.output.mkdir(
        parents=True,
        exist_ok=True,
    )

    print(
        f"Input:    {args.input}"
    )

    print(
        f"Frame AR: "
        f"{frame_aspect_ratio:.4f}"
    )

    print(
        f"Output:   {args.output}"
    )

    for cell_count in sorted(
        templates,
        key=int,
    ):
        group_templates = templates[
            cell_count
        ]

        output_paths = render_group(
            cell_count=int(
                cell_count
            ),
            templates=group_templates,
            frame_aspect_ratio=frame_aspect_ratio,
            output_directory=args.output,
        )

        print(
            f"  n={cell_count}: "
            f"{len(group_templates)} layouts"
        )

        for output_path in output_paths:
            print(
                f"    -> {output_path}"
            )


if __name__ == "__main__":
    main()