from pathlib import Path

import cv2
import numpy as np

from util.image import get_pillow_image


def seconds_to_frames(
    seconds: float,
    fps: float,
) -> int:
    """
    Convert a duration to a whole number of video frames.

    Explicit +0.5 rounding is used so that values exactly
    halfway between frame counts round upward.
    """
    return int(
        seconds * fps + 0.5
    )


def get_cv_frame(
    context: dict,
    photo: dict,
) -> np.ndarray:
    """
    Return the current in-memory photo as an OpenCV BGR frame.

    Image access remains encapsulated through util.image.
    """
    image = get_pillow_image(
        context,
        photo,
    )

    rgb = np.asarray(
        image,
        dtype=np.uint8,
    )

    return cv2.cvtColor(
        rgb,
        cv2.COLOR_RGB2BGR,
    )


def write_static_frames(
    writer: cv2.VideoWriter,
    frame: np.ndarray,
    count: int,
) -> None:
    """
    Write the same image for the requested number
    of video frames.
    """
    for _ in range(count):
        writer.write(
            frame
        )

def write_transition(
    writer: cv2.VideoWriter,
    first: np.ndarray,
    second: np.ndarray,
    count: int,
    transition_type: str,
) -> None:
    """
    Write a transition from first to second.

    Currently supported:
        cross_dissolve
    """
    if count <= 0:
        return

    if transition_type == "cross_dissolve":
        for index in range(
            1,
            count + 1,
        ):
            alpha = (
                index
                / count
            )

            frame = cv2.addWeighted(
                first,
                1.0 - alpha,
                second,
                alpha,
                0.0,
            )

            writer.write(
                frame
            )

        return

    raise ValueError(
        "Unsupported video transition: "
        f"{transition_type}"
    )


def report_summary(
    output_path: Path,
    photo_count: int,
    width: int,
    height: int,
    fps: float,
    frame_duration: float,
    transition_duration: float,
    total_frames: int,
) -> None:
    total_duration = (
        total_frames
        / fps
    )

    print(
        "\nVideo summary:"
    )

    print(
        f"  output:              "
        f"{output_path}"
    )

    print(
        f"  photos:              "
        f"{photo_count}"
    )

    print(
        f"  resolution:          "
        f"{width} x {height}"
    )

    print(
        f"  fps:                 "
        f"{fps:g}"
    )

    print(
        f"  frame duration:      "
        f"{frame_duration:.3f} sec"
    )

    print(
        f"  transition duration: "
        f"{transition_duration:.3f} sec"
    )

    print(
        f"  video duration:      "
        f"{total_duration:.3f} sec"
    )


def process(
    context: dict,
    config: dict,
) -> None:
    photos = context.get(
        "photos",
        []
    )

    if not photos:
        raise ValueError(
            "video requires at least one photo"
        )

    output_file = config.get(
        "output_file"
    )

    if not isinstance(
        output_file,
        str,
    ) or not output_file:
        raise ValueError(
            "video requires output_file"
        )

    output_path = Path(
        output_file
    )

    fps = config.get(
        "fps"
    )

    if not isinstance(
        fps,
        (int, float),
    ):
        raise ValueError(
            "video fps must be numeric"
        )

    if fps <= 0:
        raise ValueError(
            "video fps must be positive"
        )

    codec = config.get(
        "codec"
    )

    if not isinstance(
        codec,
        str,
    ) or len(codec) != 4:
        raise ValueError(
            "video codec must be a "
            "four-character codec"
        )

    frame_duration = config.get(
        "frame_duration"
    )

    if not isinstance(
        frame_duration,
        (int, float),
    ):
        raise ValueError(
            "video frame_duration "
            "must be numeric"
        )

    if frame_duration <= 0:
        raise ValueError(
            "video frame_duration "
            "must be positive"
        )

    transition = config.get(
        "transition",
        {},
    )

    if not isinstance(
        transition,
        dict,
    ):
        raise ValueError(
            "video transition "
            "must be a mapping"
        )

    transition_type = transition.get(
        "type",
        "cross_dissolve",
    )

    if transition_type != "cross_dissolve":
        raise ValueError(
            "Unsupported video transition: "
            f"{transition_type}"
        )

    fraction_duration = transition.get(
        "fraction_duration"
    )

    if not isinstance(
        fraction_duration,
        (int, float),
    ):
        raise ValueError(
            "video transition.fraction_duration "
            "must be numeric"
        )

    if not (
        0.0
        <= fraction_duration
        <= 0.5
    ):
        raise ValueError(
            "video transition.fraction_duration "
            "must be between 0.0 and 0.5"
        )

    transition_duration = (
        frame_duration
        * fraction_duration
    )

    frame_count = seconds_to_frames(
        frame_duration,
        fps,
    )

    transition_count = seconds_to_frames(
        transition_duration,
        fps,
    )

    if (
        2 * transition_count
        > frame_count
    ):
        raise ValueError(
            "video transition duration leaves "
            "a negative stationary frame duration"
        )

    #
    # Decode only the first frame initially.
    # Subsequent images are loaded one at a time.
    #
    current_frame = get_cv_frame(
        context,
        photos[0],
    )

    height, width = (
        current_frame.shape[:2]
    )

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    fourcc = cv2.VideoWriter_fourcc(
        *codec
    )

    writer = cv2.VideoWriter(
        str(output_path),
        fourcc,
        fps,
        (
            width,
            height,
        ),
    )

    if not writer.isOpened():
        raise RuntimeError(
            f"Unable to open video writer "
            f"for {output_path} "
            f"using codec {codec}"
        )

    total_frames = 0

    try:
        #
        # A single photo has no transitions.
        #
        if len(photos) == 1:
            write_static_frames(
                writer,
                current_frame,
                frame_count,
            )

            total_frames = frame_count

        else:
            #
            # The first image has no incoming transition,
            # so its stationary period includes that time.
            #
            first_static_count = (
                frame_count
                - transition_count
            )

            write_static_frames(
                writer,
                current_frame,
                first_static_count,
            )

            total_frames += (
                first_static_count
            )

            photo_count = len(photos)
            for index in range(
                1,
                photo_count,
            ):
                print("Starting source frame: ", index, " of", photo_count)

                next_frame = get_cv_frame(
                    context,
                    photos[index],
                )

                next_height, next_width = (
                    next_frame.shape[:2]
                )

                if (
                    next_width != width
                    or next_height != height
                ):
                    raise ValueError(
                        "Video frames must all have "
                        "identical dimensions: "
                        f"expected {width}x{height}, "
                        f"found "
                        f"{next_width}x{next_height}"
                    )

                write_transition(
                    writer,
                    current_frame,
                    next_frame,
                    transition_count,
                    transition_type,
                )

                total_frames += (
                    transition_count
                )

                is_last = (
                    index
                    == len(photos) - 1
                )

                if is_last:
                    #
                    # The last image has no outgoing
                    # transition.
                    #
                    static_count = (
                        frame_count
                        - transition_count
                    )

                else:
                    #
                    # Interior images reserve transition
                    # time at both ends.
                    #
                    static_count = (
                        frame_count
                        - (
                            2
                            * transition_count
                        )
                    )

                write_static_frames(
                    writer,
                    next_frame,
                    static_count,
                )

                total_frames += (
                    static_count
                )

                current_frame = (
                    next_frame
                )

    finally:
        writer.release()

    context["video"] = {
        "output_file": str(
            output_path
        ),
        "photos": len(
            photos
        ),
        "width": width,
        "height": height,
        "fps": fps,
        "codec": codec,
        "frame_duration": frame_duration,
        "transition": {
            "type": transition_type,
            "fraction_duration": (
                fraction_duration
            ),
            "duration": (
                transition_duration
            ),
        },
        "frames": total_frames,
        "duration": (
            total_frames
            / fps
        ),
    }

    if config.get(
        "report",
        False,
    ):
        report_summary(
            output_path,
            len(photos),
            width,
            height,
            fps,
            frame_duration,
            transition_duration,
            total_frames,
        )