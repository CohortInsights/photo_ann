#!/usr/bin/env python3

from io import BytesIO
import argparse
from pathlib import Path

import pymupdf

from pipeline.google import process
from util.image import get_pillow_image

MAX_PAGE_DIMENSION = 1000.0

OUTER_COLOR = (
    1.0,
    1.0,
    1.0,
)

INNER_COLOR = (
    1.0,
    1.0,
    0.0,
)

LINE_WIDTH = 4.0

OUTER_MARGIN = 0.10
INNER_MARGIN = 0.20


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Create editable footprint PDFs "
            "from Google Takeout source images."
        )
    )

    parser.add_argument(
        "--input",
        required=True,
        type=Path,
        help=(
            "Google Takeout image directory."
        ),
    )

    parser.add_argument(
        "--output",
        type=Path,
        help=(
            "Output directory. Defaults to "
            "<input>/footprints."
        ),
    )

    parser.add_argument(
        "--overwrite",
        action="store_true",
        help=(
            "Replace existing footprint PDFs."
        ),
    )

    return parser.parse_args()


def make_margin_rect(
    width: float,
    height: float,
    margin_fraction: float,
) -> pymupdf.Rect:
    return pymupdf.Rect(
        width * margin_fraction,
        height * margin_fraction,
        width * (
            1.0
            - margin_fraction
        ),
        height * (
            1.0
            - margin_fraction
        ),
    )


def add_rectangle(
    page,
    rect: pymupdf.Rect,
    name: str,
    color: tuple[
        float,
        float,
        float,
    ],
) -> None:
    annotation = (
        page.add_rect_annot(
            rect
        )
    )

    annotation.set_colors(
        stroke=color
    )

    annotation.set_border(
        width=LINE_WIDTH
    )

    annotation.set_info(
        content=name,
        title=name,
        subject=(
            "photo_ann footprint"
        ),
    )

    annotation.update()


def create_pdf(
    source_image,
    output_path: Path,
) -> None:
    image_width, image_height = (
        source_image.size
    )

    scale = min(
        1.0,
        MAX_PAGE_DIMENSION
        / max(
            image_width,
            image_height,
        ),
    )

    page_width = (
        image_width
        * scale
    )

    page_height = (
        image_height
        * scale
    )

    document = (
        pymupdf.open()
    )

    page = (
        document.new_page(
            width=page_width,
            height=page_height,
        )
    )

    buffer = BytesIO()

    source_image.save(
        buffer,
        format="JPEG",
        quality=95,
    )

    page.insert_image(
        page.rect,
        stream=buffer.getvalue(),
    )

    outer_rect = (
        make_margin_rect(
            page_width,
            page_height,
            OUTER_MARGIN,
        )
    )

    inner_rect = (
        make_margin_rect(
            page_width,
            page_height,
            INNER_MARGIN,
        )
    )

    add_rectangle(
        page,
        outer_rect,
        "outer",
        OUTER_COLOR,
    )

    add_rectangle(
        page,
        inner_rect,
        "inner",
        INNER_COLOR,
    )

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    document.save(
        output_path
    )

    document.close()


def process_photo(
    context: dict,
    photo: dict,
    output_directory: Path,
    overwrite: bool,
) -> None:
    source_path = Path(
        photo[
            "source"
        ][
            "original_image_path"
        ]
    )

    output_path = (
        output_directory
        / (
            source_path.stem
            + ".pdf"
        )
    )

    if (
        output_path.exists()
        and not overwrite
    ):
        print(
            "skip: "
            f"{output_path.name}"
        )

        return

    _, source_image = (
        get_pillow_image(
            context,
            photo,
            include_source=True,
        )
    )

    create_pdf(
        source_image,
        output_path,
    )

    print(
        "write: "
        f"{output_path.name}"
    )


def main() -> None:
    args = parse_args()

    input_directory = (
        args.input
        .expanduser()
        .resolve()
    )

    if args.output is None:
        output_directory = (
            input_directory
            / "footprints"
        )

    else:
        output_directory = (
            args.output
            .expanduser()
            .resolve()
        )

    context = {}

    config = {
        "input_directory": str(
            input_directory
        ),
        "file_types": [
            "jpg",
            "jpeg",
            "png",
        ],
    }

    process(
        context,
        config,
    )

    photos = context.get(
        "photos",
        []
    )

    print(
        f"Found {len(photos)} photos"
    )

    for photo in photos:
        process_photo(
            context,
            photo,
            output_directory,
            args.overwrite,
        )


if __name__ == "__main__":
    main()