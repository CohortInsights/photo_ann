# Photo Ann Pipeline Architecture

## 1. Purpose

The Photo Ann application processes photos through an ordered sequence of pipeline stages.

Pipeline stages share an in-memory context. Each stage may inspect or transform data produced by earlier stages, and the resulting state becomes the input to subsequent stages.

Processing stages do not write processed photos to disk. Final file creation is the responsibility of the export stage.

## 2. Pipeline Configuration

The pipeline is defined by YAML configuration.

Application configuration and run-specific configuration are recursively merged before pipeline execution. Run-specific values override application values.

Pipeline stages execute in the order in which they appear in the merged configuration.

A typical stage definition is:

```yaml
pack_frames:
  module: pack
  enabled: true
  outputs:
    - photos
    - photos[].processing.pack
  report: true
```

Each stage may define additional configuration specific to that module.

## 3. Pipeline Module Interface

Every pipeline module exposes:

```python
def process(
    context: dict,
    config: dict
) -> None:
```

`context` is the shared in-memory processing context.

It initially contains the merged application and run-specific configuration and is subsequently populated and modified by pipeline stages.

`config` is the configuration dictionary for the current pipeline stage.

Modules modify `context` in place.

## 4. Shared Photo Collection

The primary runtime data structure is:

```python
context["photos"]
```

This is an ordered list of photo records.

A photo record may contain:

```text
source
metadata.canonical
derived
annotation
processing
```

### `source`

Identifies the original source photo.

The source image path is:

```text
source.image_path
```

The source record remains useful even when later processing changes the image pixels.

### `metadata.canonical`

Contains normalized metadata independent of the original metadata source.

Pipeline stages should use canonical metadata rather than depending directly on Google Takeout or other source-specific metadata.

The canonical capture time is:

```text
metadata.canonical.photo.taken_time
```

### `derived`

Contains values calculated from canonical metadata for later processing.

### `annotation`

Contains information produced by annotation processing.

### `processing`

Contains stage-specific processing information.

Each stage owns its own namespace:

```text
processing.strip
processing.merge
processing.export
```

A stage should not modify processing information owned by another stage.

## 5. Image State and API

Image state is managed centrally by `util.image`.

Pipeline modules must not directly open source image files, read image bytes from disk, access the internal image cache, decode JPEG data, or encode JPEG data.

Modules access image state through the `util.image` API.

### JPEG Byte Access

```python
get_image(context, photo)
```

returns the current JPEG byte stream as an in-memory `BytesIO` object.

The source image is loaded from `source.image_path` on first access and cached in the shared context. Subsequent accesses use the cached representation.

```python
set_image(context, photo, data)
```

replaces the current cached JPEG byte stream.

These functions are appropriate for metadata-only transformations that should preserve compressed pixel data.

### Pillow Image Access

Pixel-processing stages use:

```python
get_pillow_image(context, photo)
```

to obtain the current image as a Pillow `Image`.

After modifying the pixels, the stage uses:

```python
set_pillow_image(context, photo, image)
```

to replace the current image state.

The conversion between JPEG bytes and Pillow images is therefore encapsulated within `util.image`.

### Image Dimensions

Stages that only require image dimensions use:

```python
get_photo_dimensions(context, photo)
```

rather than opening or decoding image data themselves.

### Canonical Photo Time

Canonical capture time is normalized through:

```python
get_photo_datetime(photo)
```

Stages requiring a `datetime` representation of `metadata.canonical.photo.taken_time` should use this function rather than independently parsing the canonical value.

### Image Export

Final image creation is performed through:

```python
write_image(context, photo, output_path, ...)
```

This function is intended for the export stage.

It writes the current in-memory image state to the requested output path and handles any required image encoding.

Only the export stage should use this API to create final processed image files.

## 6. Photo Collection Transformations

Most stages modify individual records in `context["photos"]`.

A stage may also transform the collection itself.

For example, a packing or merging stage may combine several input photos into one output frame. In this case the stage may replace multiple source photo records with a new logical photo record representing the combined frame.

The stage then replaces:

```python
context["photos"]
```

with the resulting collection.

The transformed collection becomes the input to all subsequent pipeline stages.

Logical photo records created by a transformation must retain the fields required by downstream stages.

In particular, records ultimately passed to export must provide sufficient `source` and `metadata.canonical` information for naming, chronological ordering, and metadata generation.

## 7. Declared Outputs

A pipeline stage may declare outputs in configuration:

```yaml
outputs:
  - photos
  - photos[].processing.pack
```

After the stage executes, the pipeline validates that every declared output exists.

Output paths may address the complete photo collection or values within every photo record.

Examples:

```text
photos
photos[].metadata.canonical
photos[].processing.pack
```

Declared outputs therefore form part of the contract between a pipeline module and the application.

## 8. Reporting

When:

```yaml
report: true
```

is configured for a stage, the pipeline reports its declared outputs after successful execution.

Modules may additionally provide concise stage-specific reporting when useful.

Reports are diagnostic only and do not alter pipeline state.

## 9. Disk I/O

Pipeline processing is performed in memory.

Stages may read non-image source data such as metadata when necessary, but processing stages do not directly read source image data or write processed photos to disk.

Source image access is performed through `util.image`, which loads and caches image data as required.

The export stage is responsible for writing the final photo collection to the configured output directory through `write_image()`.

## 10. Pipeline Design Principles

Pipeline modules should follow these principles:

* Operate through the shared context.
* Use canonical metadata rather than source-specific metadata where available.
* Access image state only through `util.image`.
* Perform transformations in memory.
* Preserve the results of earlier processing stages.
* Store stage-specific state under `processing.<stage>`.
* Avoid assumptions about stages that occur after the current stage except for documented pipeline contracts.
* Allow transformed photo collections to continue through the same downstream pipeline.
* Leave creation of final image files to the export stage.