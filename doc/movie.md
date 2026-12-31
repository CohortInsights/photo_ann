# Movie Generation (movie) — Requirements

## 1. Purpose

The `movie` module generates an individual animated video clip for each composition prepared by `fpack`. A composition may contain one or more source images, each with independently defined keyframe footprints.

The module will supersede the existing `video` module. Its purpose is to create photographic clips for subsequent assembly in an external movie editing application, such as iMovie, rather than to produce an entire finished movie.

## 2. Composition and cell clips

- Every composition produces one video clip, regardless of the number of images or keyframes.
- Each cell is rendered independently as a coherent sequence of frames derived from its source image and ordered keyframe footprints.
- Cell clips share the composition's timeline and are combined into a single synchronized composition clip.
- Synchronized camera movement across cells is the default artistic intent; independent pan and zoom movements are supported through per-image keyframe parameters.
- The composition layout remains stationary during the clip. Existing annotations remain stationary relative to the composition frame rather than moving with the photographic content.
- An image with a single keyframe remains stationary throughout the clip. An entirely stationary composition still produces a clip of the configured duration.

## 3. Temporal behavior

- Composition duration and movie frame rate are configurable, with defaults of six seconds and 30 frames per second.
- The default clip duration is independent of the number of images and keyframes. A composition may specify an individual duration override.
- Each cell's ordered keyframes span the entire composition duration, even when cells have different numbers of keyframes.
- Keyframe intervals have equal duration by default. Optional relative interval weights allow control over the pacing of movement at the composition level, with image-specific overrides.
- If interval weights are incompatible with a cell's actual keyframe count, equal weighting is used for that cell and a warning is reported.
- Temporal interpolation is configurable, with linear interpolation as the default and smoothstep available as an alternative.
- Temporal parameters are independent of spatial footprint generation and do not require modifying footprint PDFs.

## 4. Rendering stability

Temporal stability is a fundamental requirement. A cell clip must be treated as a concerted rendering sequence rather than a collection of independently processed still images.

- Each cell uses a consistent fill pattern throughout its clip. Synthetic image content must not change merely because the footprint moves or changes size.
- The proportion of fill visible in successive frames may change, but its underlying appearance and spatial relationship to the source image remain stable.
- Source-image aspect ratios, scaling, overlap blending, cell fitting, and borders follow the established shared spatial rendering behavior.
- Within each cell, the initial implementation requires a constant footprint aspect ratio across its keyframes, subject to a reasonable numerical tolerance. Different cells may have different footprint aspect ratios.
- A footprint aspect ratio need not match the target cell aspect ratio. The renderer accommodates this mismatch while maintaining temporal stability.
- Variable footprint aspect ratios within a cell's keyframe sequence are deferred to a future extension.

## 5. Pipeline integration

- The module runs as an optional stage in the existing photo annotation pipeline.
- `fpack` supplies a deferred callback for the keyframe data of an individual composition, including source image information, spatial geometry, and ordered footprints.
- The actual footprint geometry read from the PDF is authoritative for spatial rendering. Manifest entries supply optional temporal parameters.
- The `movie` module owns interpolation, preparation of coherent cell clips, generation of intermediate frames, and video encoding.
- Static and animated rendering share the underlying spatial rendering utilities. These utilities remain independent of PDF editing and movie encoding.
- One composition clip is generated at a time, and individual frames are rendered and encoded as needed. Resources are released before processing the next composition.
- Full-resolution image data and movie frames are not retained for the complete album. The module does not require pre-rendered full-resolution static exports.

## 6. Clip output

- Movie resolution is independently configurable. For example, a 4K composition may produce a 1080p clip from the same footprint geometry.
- The movie frame must retain the aspect ratio of the composition.
- The default output format is MP4 with H.264 encoding, suitable for import into iMovie.
- Clips are written to a configurable output directory. Each clip shares the base filename of its corresponding footprint PDF and manifest entry.
- Existing clips are regenerated and overwritten on subsequent runs. Unlike editable PDFs and manifest entries, movie clips are disposable generated products.
- Audio, transitions, clip sequencing, and final movie assembly are outside the scope of this module. These activities are performed in an external movie editing application.

## 7. Scope and implementation priorities

This document defines functional requirements and architectural boundaries. Configuration schemas, interpolation mathematics, fill preparation, callback interfaces, encoding details, and testing belong in a separate implementation design document.

The first implementation milestone is to refactor the existing spatial rendering utility for shared use by static export and movie generation, preserving existing static output. Keyframe support in `fpack` must then be established before implementing animated clip rendering.

