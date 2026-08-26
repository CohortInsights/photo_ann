# Photo Ann Design

## 1. Canonical Metadata Model

Photo Ann will normalize metadata from Google Takeout, embedded image metadata, user-supplied metadata, and derived metadata into a canonical metadata model.

The original Google Takeout metadata files will remain unchanged.

```text
Google Takeout metadata
Embedded photo metadata
User-supplied metadata
        ↓
Canonical metadata
        ↓
Derived metadata
        ↓
Annotation and output processing
```

## 2. Canonical Metadata Mapping

The canonical metadata model defines the information used by Photo Ann. Google Takeout metadata is one source from which canonical elements are populated.

| Canonical Element      | Google Takeout Element     | Notes                            |
| ---------------------- | -------------------------- | -------------------------------- |
| `source.filename`      | `title`                    | Source photo filename            |
| `description`          | `description`              | Google Photos description        |
| `photo.taken_time`     | `photoTakenTime.timestamp` | Photo date/time                  |
| `location.latitude`    | `geoData.latitude`         | Latitude                         |
| `location.longitude`   | `geoData.longitude`        | Longitude                        |
| `location.altitude`    | `geoData.altitude`         | Altitude                         |
| `google.creation_time` | `creationTime.timestamp`   | Google Photos creation time      |
| `google.image_views`   | `imageViews`               | Google Photos view count         |
| `google.archived`      | `archived`                 | Google Photos archive status     |
| `google.url`           | `url`                      | Google Photos URL                |
| `google.origin`        | `googlePhotosOrigin`       | Google Photos origin information |

Additional mappings will be added as needed after examining representative Takeout files and embedded JPEG metadata.

## 3. Canonical Metadata Structure

An initial canonical record is:

```json
{
  "source": {
    "filename": "P1030055.JPG"
  },
  "photo": {
    "taken_time": "2012-11-24T16:07:37Z"
  },
  "description": "",
  "location": {
    "latitude": 0.0,
    "longitude": 0.0,
    "altitude": 0.0
  },
  "google": {
    "creation_time": "2026-08-16T21:57:20Z",
    "image_views": 2,
    "archived": true,
    "url": "...",
    "origin": {}
  },
  "user": {},
  "derived": {}
}
```

The canonical representation may initially exist only in memory.

## 4. Photo-to-Metadata Association

Google Takeout photos and their supplemental metadata are associated by filename.

```text
P1030055.JPG
P1030055.JPG.supplemental-metadata.json
```

The JSON `title` may be used as an additional consistency check.

Special naming cases will be handled as they are encountered in representative Takeout data.

## 5. Annotation Processing

Annotations are generated from canonical metadata rather than directly from Google Takeout metadata.

```text
Canonical metadata
        ↓
Derived annotation values
        ↓
Annotation formatting
        ↓
Annotation placement
        ↓
Output photo
```

Annotation formatting supports:

* Font type
* Font size
* Font color

Annotation placement is anchored to one of four corners:

* `LL` — lower left
* `TL` — top left
* `LR` — lower right
* `TR` — top right

## 6. Portrait Merge Processing

Portrait photos may be merged in pairs after annotation.

A photo is a merge candidate when its width-to-height aspect ratio is less than or equal to the configured `max_aspect_ratio`.

Candidates are paired in their existing order. Each pair is resized to the height of the taller image while preserving aspect ratio and joined side-by-side, with the first photo on the left. If there is an unmatched final candidate, it remains unchanged.

## 7. Output Processing

Photo Ann will use the image as it exists in the input directory as the source image. Any cropping, rotation, or other image modifications performed before processing are therefore preserved.

Selected canonical metadata will be written to the output JPEG where appropriate.

The detailed mapping from canonical metadata to embedded JPEG metadata will be established after representative JPEG metadata has been examined.

## 8. Data Stripping

Before writing output metadata, Photo Ann will remove legacy metadata known to potentially interfere with synchronization or import into Google Photos and related services.

Initially this includes:

* Picasa-specific metadata
* Picasa XMP metadata
* Legacy embedded EXIF thumbnails associated with these files

Metadata stripping will not alter the underlying JPEG image content.

Additional metadata may be added to the stripping rules if problematic legacy metadata is identified during testing.

## 9. Processing Configuration

Photo Ann processing will be driven by a YAML configuration file.

Processing occurs as an ordered pipeline:

```text
read_google_photos
        ↓
strip_metadata
        ↓
draw_annotations
        ↓
merge_portrait
        ↓
export_photos
```

Pipeline stages operate on the shared in-memory photo data. The export stage writes the final processed images to disk.

The YAML file will define all user-supplied inputs required for import, processing, annotation, and export.

The configuration will include:

### Input

* Source album directory
* Supported input file types
* Whether Google Takeout supplemental metadata should be read
* Optional user-supplied metadata associated with the album or subjects

### Annotation

* Metadata fields to include in annotations
* Annotation text format
* Font type
* Font size
* Font color
* Annotation placement (`LL`, `TL`, `LR`, or `TR`)

### Derived Metadata

* User-supplied values used to calculate derived annotation fields
* Rules for derived values such as age at the time of the photo

### Metadata Processing

* Metadata fields to preserve
* Metadata fields to write to output JPEGs
* Legacy metadata to strip
* Optional metadata enrichment features

### Output

* Output directory
* Output filename behavior
* Whether unchanged photos are copied to the output album
* Output image format and quality settings

An example configuration may take the following form:

```yaml
input:
  directory: /path/to/google-takeout-album
  read_takeout_metadata: true

annotation:
  fields:
    - photo.month_year
    - derived.misty_age
  font:
    type: Helvetica
    size: 36
    color: white
  placement: LL

merge_portrait:
  max_aspect_ratio: 0.80

derived:
  misty_birthdate: 2001-03-15

metadata:
  preserve:
    - photo.taken_time
    - description
    - location
  strip:
    - picasa

output:
  directory: /path/to/output-album
  copy_unmodified: true
  format: jpeg
```

The exact YAML schema will be refined as implementation begins.
