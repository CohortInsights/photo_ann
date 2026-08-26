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
image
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

### `image`

When present:

```python
photo["image"]
```

contains the current pixel-modified Pillow `Image`.

Pixel-processing stages should use this image in preference to reopening the original source image.

### `derived`

Contains values calculated from canonical metadata for later processing.

### `annotation`

Contains information produced by annotation processing.

### `processing`

Contains stage-specific processing information.

Each stage owns its own namespace:

```text
processing.strip
processing.pack
processing.export
```

A stage should not modify processing information owned by another stage.

## 5. Image State

Photo Ann supports two forms of in-memory image state.

### JPEG Byte State

The current JPEG byte stream is accessed through:

```python
get_image(context, photo)
set_image(context, photo, data)
```

`get_image()` loads `source.image_path` from disk on first access and caches the resulting `BytesIO` object in the shared context.

Subsequent accesses use the cached representation.

`set_image()` replaces the cached byte stream in memory.

This representation allows metadata-only transformations to modify JPEG metadata while preserving compressed image data.

### Pixel Image State

Stages that modify image pixels may place a Pillow image in:

```python
photo["image"]
```

Once present, this represents the current pixel state of the photo.

Subsequent pixel-processing stages should operate on this image rather than reopening the original source image.

This allows transformations to accumulate through the pipeline without intermediate files.

## 6. Photo Collection Transformations

Most stages modify individual records in `context["photos"]`.

A stage may also transform the collection itself.

For example, a packing stage may combine several input photos into one output frame. In this case the stage may replace multiple source photo records with a new logical photo record representing the packed frame.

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

Stages may read source images when necessary, but processing stages do not write processed photos to disk.

The export stage is responsible for writing the final photo collection to the configured output directory.

If a photo contains:

```python
photo["image"]
```

export writes that processed Pillow image and reconstructs required EXIF metadata from canonical metadata.

Otherwise, export may write the current cached JPEG byte stream directly without recompressing the image.

## 10. Pipeline Design Principles

Pipeline modules should follow these principles:

* Operate through the shared context.
* Use canonical metadata rather than source-specific metadata where available.
* Perform transformations in memory.
* Preserve the results of earlier processing stages.
* Store stage-specific state under `processing.<stage>`.
* Avoid assumptions about stages that occur after the current stage except for documented pipeline contracts.
* Allow transformed photo collections to continue through the same downstream pipeline.
* Leave creation of final files to the export stage.
