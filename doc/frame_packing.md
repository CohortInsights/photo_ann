# Photo Frame Packing Design

## 1. Purpose

The frame packing feature creates standardized photo frames containing one or more source photos.

The primary goals are:

* Produce output frames with identical pixel dimensions and a 4:3 aspect ratio.
* Prevent downstream systems such as Aura from cropping source photos.
* Preserve cropping decisions already made by the user.
* Pack as many chronologically related photos as practical into a frame.
* Support output frames that can later be used directly as frames in a movie.
* Provide consistent dimensions for annotation and other image processing.

The packing algorithm will not crop source photos.

## 2. Frame Dimensions

All output frames produced by a single packing run will have identical dimensions and a 4:3 aspect ratio.

The minimum frame dimensions are supplied by configuration.

For example:

```yaml id="rq7c0f"
frame:
  min_width: 1600
  min_height: 1200
```

A configuration intended for a larger display may specify substantially larger minimum dimensions.

Before packing begins, the complete set of photos will be examined to determine whether the configured minimum frame dimensions are large enough to support the available layouts without downscaling source photos.

If larger dimensions are required, the frame dimensions will be increased while preserving the configured aspect ratio.

The resulting frame dimensions are determined once for the packing run and are used for every output frame produced by that run.

## 3. Layouts

A layout divides the frame into predefined rectangular cells. Each cell contains one photo.

Layouts will support between one and six photos.

Initial layouts include:

### One Photo

* One full-frame cell.

### Two Photos

* Two equal vertical cells.
* Two equal horizontal cells.

### Three Photos

Three layouts are supported:

* Three equal vertical cells.
* Three equal horizontal cells.
* One half-frame cell and two quarter-frame cells.

The split layout is:

```text id="dvs7iz"
+----------+----------+
|          |          |
|          |    B     |
|          |          |
|    A     +----------+
|          |          |
|          |    C     |
|          |          |
+----------+----------+
```

### Four Photos

* Four equal cells in a 2 x 2 grid.

### Five Photos

* A predefined five-cell layout.

### Six Photos

* Six equal cells in a 3 x 2 grid.

Layout definitions will be represented in configuration so additional layouts can be added without changing the packing algorithm.

## 4. Photo Placement Within Cells

A source photo may be assigned to a cell when its dimensions do not exceed the dimensions of that cell.

Once assigned, the photo may be uniformly enlarged to make maximum use of the cell while preserving its aspect ratio.

Photos will not be:

* Cropped.
* Distorted.
* Downscaled as part of packing.

Any area remaining between the enlarged photo and its cell boundaries will be filled using the configured fill method.

The initial fill method will use mirrored image content with blur applied to the replicated region.

This processing does not alter the visible content selected by the user's original crop.

## 5. Time Windows

Photos are eligible to appear together based on their canonical photo dates.

For every photo in the album, that photo is treated as the center of a time window. Eligible photos are found both before and after the center photo.

The window is controlled by:

```yaml id="03v0yp"
max_day_gap: 1
```

The comparison is performed at calendar-day resolution. A value of `1`, for example, permits photos whose dates differ from the center photo by no more than one day.

There is no limit on the number of photos that may occur within the time window. The maximum number of photos in an output frame is determined by the supported layouts.

## 6. Candidate Group Discovery

Candidate groups are discovered for every photo before any photos are assigned to output frames.

For each photo:

1. Treat the photo as the center of a time window.
2. Find all photos within the configured time window in both chronological directions.
3. Begin with the largest supported frame size, currently six photos.
4. Examine combinations of six eligible photos against the available six-cell layouts.
5. If no six-photo combination can be packed, examine five-photo combinations.
6. Continue with four, three, two, and finally one photo.
7. Record the largest valid candidate grouping associated with the center photo.

The search stops at the first value of `N` for which a valid packing can be found because maximizing the number of photos in a frame is the primary objective.

No photos are marked as used during candidate discovery.

A photo may therefore initially participate in multiple candidate groups.

## 7. Layout Evaluation

For a candidate combination containing `N` photos, each supported `N`-cell layout is evaluated.

Photos and cells are ordered deterministically so that larger photos are considered for larger cells first.

A layout is valid when every photo can be assigned to a cell without cropping or downscaling.

Where multiple layouts or photo combinations are valid for the same value of `N`, a deterministic tie-breaking rule will be used.

The primary packing objective remains the number of photos in the frame rather than an aesthetic score.

## 8. Group Assignment

Group assignment occurs only after candidate discovery has been completed for the entire album.

Candidate groups are processed by descending photo count:

```text id="4h1rcw"
N=6
N=5
N=4
N=3
N=2
N=1
```

All groups at a particular value of `N` are processed before groups at the next smaller value.

Within the same value of `N`, preference is given to candidate groups having the fewest overlaps with other currently available groups.

This protects high-density packing opportunities from losing photos unnecessarily to competing groups.

When a group is selected:

1. Its photos are assigned to the output frame.
2. Those photos are marked as used.
3. Other candidate groups containing any of those photos become unavailable.
4. Overlap information for the remaining groups at that value of `N` is recalculated.
5. Processing continues until no valid groups remain at that value of `N`.

The algorithm then proceeds to `N-1`.

Single-photo frames are therefore created last from photos that could not be assigned to larger groups.

## 9. Deterministic Behavior

The packing process should produce the same output when run repeatedly against the same input photos and configuration.

Deterministic ordering will be used whenever multiple choices are otherwise equivalent.

Relevant ordering information includes:

* Canonical photo date/time.
* Native image dimensions.
* Largest image dimension.
* Original album position or source filename.

Exact tie-breaking rules may be refined during implementation.

## 10. Configuration

The initial configuration for frame packing will include:

```yaml id="8dkylw"
pack_frames:
  module: pack
  enabled: true

  frame:
    min_width: 1600
    min_height: 1200
    aspect_ratio: 4:3

  grouping:
    max_day_gap: 1
    max_photos_per_frame: 6

  packing:
    crop: false
    allow_downscale: false
    upscale_to_cell: true
    photo_order: largest_dimension

  fill:
    method: mirror
    blur_radius: 20

  layouts:
    # Layout definitions for 1 through 6 photos

  outputs:
    - photos
    - photos[].processing.pack

  report: true
```

The detailed cell definitions for the supported layouts will be added to the configuration as the layouts are finalized.
