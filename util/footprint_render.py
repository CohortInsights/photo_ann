"""Render edited footprints in composition coordinates, independent of PDFs."""
import math
import numpy as np
from PIL import Image, ImageOps, ImageColor
from util.fill import fill_image


def draw_internal_borders(pixels, owners, counts, width):
    """Paint shared edges only, never the perimeter or blended pixels."""
    if width <= 0:
        return
    single = counts == 1
    mask = np.zeros(counts.shape, dtype=bool)
    for axis in (0, 1):
        labels = np.swapaxes(owners, axis, 0)
        valid = np.swapaxes(single, axis, 0)
        dest = np.swapaxes(mask, axis, 0)
        seams = (labels[:-1] != labels[1:]) & valid[:-1] & valid[1:]
        n = labels.shape[0]
        for offset in range(min(width // 2, n - 1)):
            length = n - 1 - offset
            dest[:length] |= (seams[offset:] & valid[:length]
                              & (labels[:length] == labels[offset:n-1]))
        for offset in range(min(width - width // 2, n - 1)):
            length = n - 1 - offset
            dest[1+offset:] |= (seams[:length] & valid[1+offset:]
                                & (labels[1+offset:] == labels[1:1+length]))
    pixels[mask] = 0


def render_composition(composition: dict, background='black', *,
                       target_frame: dict, fill_config: dict, border_width: int = 0) -> Image.Image:
    if not isinstance(border_width, int) or border_width < 0:
        raise ValueError('border_width must be a nonnegative integer')
    bounds = composition['bounds']
    ox, oy = bounds['x'], bounds['y']
    width = max(1, round(bounds['width']))
    height = max(1, round(bounds['height']))
    # Map the exact edited bounds onto the integer raster.
    sx, sy = width / bounds['width'], height / bounds['height']
    sums = np.zeros((height, width, 3), dtype=np.float32)
    counts = np.zeros((height, width), dtype=np.uint32)
    owners = np.zeros((height, width), dtype=np.uint32) if border_width else None
    for index, geometry in enumerate(composition['footprints'], start=1):
        rect = geometry['placement']
        selected = geometry['effective_footprint']
        if rect['width'] <= 0 or rect['height'] <= 0:
            continue
        # Include pixels whose centers lie inside the half-open footprint.
        left = max(0, math.ceil((rect['x'] - ox) * sx - 0.5))
        top = max(0, math.ceil((rect['y'] - oy) * sy - 0.5))
        right = min(width, math.ceil((rect['x'] + rect['width'] - ox) * sx - 0.5))
        bottom = min(height, math.ceil((rect['y'] + rect['height'] - oy) * sy - 0.5))
        if right <= left or bottom <= top:
            continue
        transform = geometry['transform']
        scale = transform['scale']
        tx, ty = transform['translate_x'], transform['translate_y']
        if not math.isfinite(scale) or scale <= 0:
            raise ValueError('Invalid source scale')
        with Image.open(geometry['original_image_path']) as original:
            image = ImageOps.exif_transpose(original).convert('RGB')
            source = geometry['source']
            if image.size != (source['width'], source['height']):
                raise ValueError(f"Source dimensions changed: {geometry['original_image_path']}")
            # Map output placement back to the independently selected source.
            rx = selected['width'] / rect['width']
            ry = selected['height'] / rect['height']
            tile = image.transform(
                (right-left, bottom-top), Image.Transform.AFFINE,
                (rx/(scale*sx), 0,
                 (selected['x'] + (ox+left/sx-rect['x'])*rx-tx)/scale,
                 0, ry/(scale*sy),
                 (selected['y'] + (oy+top/sy-rect['y'])*ry-ty)/scale),
                resample=Image.Resampling.BICUBIC,
            )
        sums[top:bottom, left:right] += np.asarray(tile)
        counts[top:bottom, left:right] += 1
        if owners is not None:
            owners[top:bottom, left:right] = index
    covered = counts != 0
    np.divide(sums, counts[..., None], out=sums, where=covered[..., None])
    sums[~covered] = ImageColor.getcolor(background, 'RGB')
    tw, th = target_frame['width'], target_frame['height']
    if owners is not None:
        fit_scale = min(tw / width, th / height)
        raster_border = max(1, round(border_width / fit_scale))
        draw_internal_borders(sums, owners, counts, raster_border)
    del owners
    image = Image.fromarray(np.rint(sums).clip(0, 255).astype(np.uint8))
    del sums, counts, covered
    tw, th = target_frame['width'], target_frame['height']
    if image.size == (tw, th):
        return image
    try:
        result = fill_image(image, tw, th, fill_config)
    except Exception:
        image.close()
        raise
    if result is not image:
        image.close()
    return result
