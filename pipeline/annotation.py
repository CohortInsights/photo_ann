from datetime import date, datetime
from io import BytesIO
import re

from PIL import (
    Image,
    ImageColor,
    ImageDraw,
    ImageFont,
)

from util.image import (
    get_image,
    set_image,
)


VALID_PLACEMENTS = {
    "LL",
    "LR",
    "TL",
    "TR",
}


def resolve_value(
    data: dict,
    path: str
):
    """
    Resolve a dotted path from a dictionary.

    Examples:
        photo.taken_time
        derived.misty_age
    """
    value = data

    for part in path.split("."):
        value = value[
            part
        ]

    return value


def parse_date(
    value
) -> date:
    """
    Convert supported date representations
    to a date.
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

        #
        # Unix timestamp stored as text.
        #
        if value.isdigit():
            return datetime.fromtimestamp(
                int(
                    value
                )
            ).date()

        #
        # ISO timestamps from Google commonly
        # end in Z.
        #
        if value.endswith(
            "Z"
        ):
            value = (
                value[:-1]
                + "+00:00"
            )

        try:
            return datetime.fromisoformat(
                value
            ).date()

        except ValueError:
            pass

        try:
            return date.fromisoformat(
                value
            )

        except ValueError:
            pass

    raise ValueError(
        f"Unsupported date value: {value!r}"
    )


def calculate_age(
    birthdate_value,
    photo_date_value
) -> str:
    """
    Calculate a compact human-readable age.

    Examples:
        6 months
        1 year 6 months
        2.5 years
        7.2 years
    """
    birthdate = parse_date(
        birthdate_value
    )

    photo_date = parse_date(
        photo_date_value
    )

    if photo_date < birthdate:
        raise ValueError(
            f"Photo date {photo_date} "
            f"precedes birthdate {birthdate}"
        )

    years = (
        photo_date.year
        - birthdate.year
    )

    months = (
        photo_date.month
        - birthdate.month
    )

    if (
        photo_date.day
        < birthdate.day
    ):
        months -= 1

    if months < 0:
        years -= 1
        months += 12

    #
    # Age 2 years and older:
    # display decimal years.
    #
    if years >= 2:
        decimal_age = (
            years
            + months / 12
        )

        return (
            f"{decimal_age:.1f} years"
        )

    #
    # Under one year:
    # display months only.
    #
    if years == 0:
        if months == 1:
            return "1 month"

        return (
            f"{months} months"
        )

    #
    # Between one and two years:
    # retain years and months.
    #
    if months == 0:
        return "1 year"

    if months == 1:
        return "1 year 1 month"

    return (
        f"1 year {months} months"
    )


def build_derived_values(
    canonical: dict,
    config: dict
) -> dict:
    """
    Build configured derived metadata values.
    """
    derived = {}

    for (
        name,
        derived_config
    ) in config.get(
        "derived",
        {}
    ).items():

        derived_type = (
            derived_config.get(
                "type"
            )
        )

        if derived_type == "age":
            birthdate = (
                derived_config[
                    "birthdate"
                ]
            )

            source_date_path = (
                derived_config[
                    "source_date"
                ]
            )

            source_date = resolve_value(
                canonical,
                source_date_path
            )

            derived[
                name
            ] = calculate_age(
                birthdate,
                source_date
            )

        else:
            raise ValueError(
                "Unsupported derived "
                f"metadata type: "
                f"{derived_type}"
            )

    return derived


def month_year(
    value
) -> str:
    """
    Convert a date value to display form.

    Example:
        Sep 2001
    """
    parsed = parse_date(
        value
    )

    return parsed.strftime(
        "%b %Y"
    )


def resolve_annotation_value(
    field_name: str,
    canonical: dict,
    derived: dict
):
    """
    Resolve a value referenced by the
    annotation format string.

    photo.month_year is a built-in
    presentation field derived from
    photo.taken_time.
    """
    if (
        field_name
        == "photo.month_year"
    ):
        taken_time = resolve_value(
            canonical,
            "photo.taken_time"
        )

        return month_year(
            taken_time
        )

    if field_name.startswith(
        "derived."
    ):
        return resolve_value(
            {
                "derived": derived
            },
            field_name
        )

    return resolve_value(
        canonical,
        field_name
    )


def format_annotation(
    format_string: str,
    canonical: dict,
    derived: dict
) -> str:
    """
    Replace fields such as:

        {photo.month_year}
        {derived.misty_age}

    with their resolved values.
    """

    def replace(
        match
    ):
        field_name = (
            match.group(
                1
            ).strip()
        )

        value = (
            resolve_annotation_value(
                field_name,
                canonical,
                derived
            )
        )

        return str(
            value
        )

    return re.sub(
        r"\{([^{}]+)\}",
        replace,
        format_string
    )


def load_font(
    font_name: str,
    font_size: int
):
    """
    Load a TrueType font.

    Common macOS font locations are
    checked if Pillow cannot resolve
    the configured font directly.
    """
    candidates = [
        font_name,
        f"{font_name}.ttf",
        f"{font_name}.otf",
        (
            "/System/Library/Fonts/"
            f"{font_name}.ttf"
        ),
        (
            "/System/Library/Fonts/"
            f"{font_name}.otf"
        ),
        (
            "/Library/Fonts/"
            f"{font_name}.ttf"
        ),
        (
            "/Library/Fonts/"
            f"{font_name}.otf"
        ),
    ]

    if (
        font_name.lower()
        == "helvetica"
    ):
        candidates.extend(
            [
                (
                    "/System/Library/"
                    "Fonts/Helvetica.ttc"
                ),
                (
                    "/System/Library/"
                    "Fonts/"
                    "HelveticaNeue.ttc"
                ),
            ]
        )

    for candidate in candidates:
        try:
            return (
                ImageFont.truetype(
                    candidate,
                    font_size
                )
            )

        except OSError:
            continue

    raise ValueError(
        f"Unable to load font "
        f"'{font_name}'"
    )


def get_text_position(
    image_size,
    text_bbox,
    placement: str,
    text_padding: int,
    edge_margin: int
):
    """
    Calculate annotation box position.

        LL  lower left
        LR  lower right
        TL  top left
        TR  top right
    """
    (
        image_width,
        image_height
    ) = image_size

    text_width = (
        text_bbox[2]
        - text_bbox[0]
    )

    text_height = (
        text_bbox[3]
        - text_bbox[1]
    )

    box_width = (
        text_width
        + text_padding * 2
    )

    box_height = (
        text_height
        + text_padding * 2
    )

    if placement == "TL":
        x = edge_margin
        y = edge_margin

    elif placement == "TR":
        x = (
            image_width
            - box_width
            - edge_margin
        )

        y = edge_margin

    elif placement == "LL":
        x = edge_margin

        y = (
            image_height
            - box_height
            - edge_margin
        )

    elif placement == "LR":
        x = (
            image_width
            - box_width
            - edge_margin
        )

        y = (
            image_height
            - box_height
            - edge_margin
        )

    else:
        raise ValueError(
            "Invalid annotation placement "
            f"'{placement}'. "
            "Expected one of: "
            "LL, LR, TL, TR"
        )

    return (
        x,
        y,
        box_width,
        box_height
    )


def draw_annotation(
    image: Image.Image,
    text: str,
    font_config: dict
) -> Image.Image:
    """
    Draw annotation text and optional
    translucent background onto an
    in-memory image.

    Annotation geometry scales with
    image height so it appears visually
    consistent across resolutions.
    """
    font_type = (
        font_config[
            "type"
        ]
    )

    height_fraction = float(
        font_config[
            "height_fraction"
        ]
    )

    text_color = (
        font_config[
            "text_color"
        ]
    )

    bg_color = (
        font_config.get(
            "bg_color"
        )
    )

    bg_opacity = float(
        font_config.get(
            "bg_opacity",
            1.0
        )
    )

    placement = (
        font_config[
            "placement"
        ].upper()
    )

    if (
        placement
        not in VALID_PLACEMENTS
    ):
        raise ValueError(
            "Invalid annotation placement "
            f"'{placement}'. "
            "Expected one of: "
            "LL, LR, TL, TR"
        )

    if not (
        0.0
        <= bg_opacity
        <= 1.0
    ):
        raise ValueError(
            "bg_opacity must be "
            "between 0.0 and 1.0"
        )

    if height_fraction <= 0:
        raise ValueError(
            "height_fraction must "
            "be greater than zero"
        )

    #
    # Scale all annotation geometry
    # according to image height.
    #
    font_size = max(
        1,
        round(
            image.height
            * height_fraction
        )
    )

    text_padding = max(
        1,
        round(
            image.height
            * 0.013
        )
    )

    edge_margin = max(
        1,
        round(
            image.height
            * 0.026
        )
    )

    font = load_font(
        font_type,
        font_size
    )

    #
    # Work in RGBA so the annotation
    # background can be translucent.
    #
    base = image.convert(
        "RGBA"
    )

    overlay = Image.new(
        "RGBA",
        base.size,
        (
            0,
            0,
            0,
            0
        )
    )

    draw = ImageDraw.Draw(
        overlay
    )

    text_bbox = draw.textbbox(
        (
            0,
            0
        ),
        text,
        font=font
    )

    (
        x,
        y,
        box_width,
        box_height
    ) = get_text_position(
        base.size,
        text_bbox,
        placement,
        text_padding,
        edge_margin
    )

    if bg_color:
        rgb = (
            ImageColor.getrgb(
                bg_color
            )
        )

        alpha = round(
            bg_opacity
            * 255
        )

        draw.rectangle(
            (
                x,
                y,
                x + box_width,
                y + box_height
            ),
            fill=(
                *rgb,
                alpha
            )
        )

    #
    # textbbox may have non-zero
    # offsets, so compensate for them.
    #
    text_x = (
        x
        + text_padding
        - text_bbox[0]
    )

    text_y = (
        y
        + text_padding
        - text_bbox[1]
    )

    draw.text(
        (
            text_x,
            text_y
        ),
        text,
        font=font,
        fill=text_color
    )

    result = (
        Image.alpha_composite(
            base,
            overlay
        )
    )

    return result.convert(
        "RGB"
    )


def get_source_image(
    context: dict,
    photo: dict
) -> Image.Image:
    """
    Return the current image from the shared
    in-memory image cache as a PIL image.

    The source file is loaded by get_image()
    only if it has not already been cached.
    """
    image_data = get_image(
        context,
        photo
    )

    with Image.open(
        image_data
    ) as image:
        result = image.convert(
            "RGB"
        ).copy()

    image_data.seek(
        0
    )

    return result


def store_image(
    context: dict,
    photo: dict,
    image: Image.Image
) -> None:
    """
    Encode a PIL image and replace the current
    cached image contents.

    No data is written to disk.
    """
    output = BytesIO()

    image.save(
        output,
        format="JPEG",
        quality=95
    )

    set_image(
        context,
        photo,
        output.getvalue()
    )


def process(
    context: dict,
    config: dict
) -> None:
    """
    Apply configured annotations to every photo.

    Declared outputs:

        photos[].derived
        photos[].annotation

    Pixel changes are written to the shared
    in-memory image cache through set_image().

    This module writes no files.
    """
    photos = context.get(
        "photos",
        []
    )

    format_string = (
        config[
            "format"
        ]
    )

    font_config = (
        config[
            "font"
        ]
    )

    for photo in photos:
        canonical = (
            photo[
                "metadata"
            ][
                "canonical"
            ]
        )

        derived = (
            build_derived_values(
                canonical,
                config
            )
        )

        text = (
            format_annotation(
                format_string,
                canonical,
                derived
            )
        )

        image = get_source_image(
            context,
            photo
        )

        annotated_image = (
            draw_annotation(
                image,
                text,
                font_config
            )
        )

        store_image(
            context,
            photo,
            annotated_image
        )

        photo[
            "derived"
        ] = derived

        photo[
            "annotation"
        ] = {
            "text": text,
            "placement": (
                font_config[
                    "placement"
                ].upper()
            ),
        }