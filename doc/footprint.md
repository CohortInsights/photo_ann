# Footprint Design

## 1. Purpose

A footprint is a rectangular region of an original photograph.

It describes image geometry without modifying, cropping, or resampling the
source photograph. A photograph may have no explicit footprints, one footprint,
or multiple footprints.

Footprints are independent of the mechanism used to create, edit, store, or
retrieve them.

## 2. Application-Facing Representation

A footprint is represented conceptually by four coordinates:

```text
(x0, y0, x1, y1)
```

The coordinates identify the upper-left and lower-right corners of an
axis-aligned rectangle in the coordinate space of the original photograph.

The proposed canonical representation uses normalized coordinates relative
to the full original image, with the origin at its upper-left corner.
Coordinates convert to source pixels using the original image dimensions.

A valid footprint has positive width and height and lies within the original
image. The image orientation used to interpret the coordinates must agree
with the orientation of the source image used for rendering.

The application must be able to associate each footprint with its original
photograph and its intended role. The exact metadata fields and persistence
format remain to be defined.

No footprint requires a separately cropped or resampled image.

## 3. Interpretation by Consumers

A footprint is a general geometric primitive. Its interpretation belongs to
the application consuming it.

### 3.1 Cell Fitting and Packing

The inner and outer footprint semantics are defined in `cell_fit.md`.

- The outer footprint bounds acceptable real image content.
- The optional inner footprint defines the preferred composition and the
  minimum content that must remain visible.
- When both exist, the inner footprint must be contained within the outer.
- When no explicit outer footprint exists, the full image is the effective
  outer footprint.

Both `pack` and `vpack` use these semantics through the shared cell-fitting
design.

### 3.2 Video Animation (Future)

Two footprints may define the starting and ending viewing rectangles for
pan/zoom animation within a photograph.

The two animation footprints need not have the same size, aspect ratio,
center, or containment relationship.

The video module interprets them as animation endpoints, rather than as
inner and outer cropping constraints. Detailed interpolation and rendering
behavior belongs in the video design.

## 4. Separation of Responsibilities

The footprint creation and editing mechanism is an independent subsystem.
Its output is footprint geometry associated with an original photograph.

```text
footprint creation / editing / extraction
                    |
                    v
         canonical footprint data
                    |
         +----------+----------+
         |          |          |
       pack       vpack      video
         |          |
         +---- cell_fit
```

Application code consumes only the canonical footprint data. It must not
depend on:

- the editor used to create or modify footprints
- the format of the editing document
- the annotation colors or other editor-specific properties
- the method used to recover coordinates from an editing document

The image-processing pipeline must continue to use the standard image API
defined in `pipeline.md`.

A different footprint creation and editing implementation must be
substitutable without requiring any changes to the consuming modules.

## 5. Current Implementation: PDF Annotation Workflow

The standalone utility `scripts/create_footprints.py` currently creates
a PDF for each source JPEG in an input directory.

For example:

```bash
python scripts/create_footprints.py --input /path/to/photos
```

Each PDF contains the original photograph and two editable rectangle
annotations. The current convention is a white outer rectangle and a
yellow inner rectangle, with a four-point border.

The user can open the PDF in macOS Preview, move or resize the rectangles,
and save the PDF. This is a non-destructive editing operation: the
source JPEG is unchanged.

The rectangle annotations retain their geometric coordinates separately
from the displayed image.

The PDF generation and Preview editing workflow has been verified.
PyMuPDF has also successfully recovered both rectangle annotations,
including their coordinates, stroke colors, and annotation metadata, from
a PDF edited and saved in Preview.

These implementation details are private to the footprint subsystem.
They are not part of the application-facing footprint contract.

## 6. Footprint Extraction (Future)

A complementary extraction utility will read the edited annotations,
identify their roles, and convert their coordinates to the original
photograph's coordinate space.

For the PDF implementation, this requires accounting for:

- the placement and orientation of the photograph within the PDF page
- the annotation coordinate system
- the relationship between annotation bounds, stroke width, and the
  intended viewing rectangle

Extraction will validate the resulting rectangles and associate them with
the correct original photograph before making them available to the
pipeline as canonical footprint data.

The production extraction utility and its integration with the pipeline
have not yet been implemented or verified.

## 7. Design Principle

> A footprint is geometry, not a transformed image and not an editing
> document.

Footprint consumers must depend only on that geometry and its meaning.
The mechanism for creating and editing footprints may be replaced with
zero changes to the rest of the project.
