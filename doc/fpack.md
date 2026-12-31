# Footprint Packing (fpack) — Requirements

## 1. Purpose

The `fpack` module creates photographic compositions from one or more source images using automatically selected layouts and editable footprints. It extends conventional packing by allowing the user to control the photographic content and spatial relationships within a composition.

The keyframe extension generalizes a single footprint into a sequence of footprints for each image. This supports both static image export and downstream motion rendering, without coupling footprint generation to movie production.

## 2. Composition requirements

- `fpack` operates as a normal, optional pipeline module, replacing conventional packing when selected.
- Existing grouping, layout selection, and source-image assignment behavior is retained.
- Explicitly grouped images form a composition using a layout selected for their aspect ratios. Other images use conventional packing.
- The selected layout provides the initial composition. Manual footprint edits may change its spatial arrangement, introduce overlaps, or extend beyond the original image boundaries.
- The default generated composition must be usable without manual editing.
- Rendering preserves source-image aspect ratios and retains the established fill, blending, and border behavior.

## 3. Keyframes

- Every image has one or more ordered rectangular footprints. A single keyframe represents the existing static-image behavior.
- Each generated keyframe specifies zoom and independent positions along the initially cropped and uncropped dimensions.
- Zoom of 1.0 retains the baseline footprint; greater values zoom in and smaller positive values zoom out. Automatically generated footprints retain their baseline aspect ratio.
- Position is a continuous alignment value from 0 to 1: top to bottom for the vertical dimension and left to right for the horizontal dimension. A value of 0.5 centers the footprint. This convention also applies when footprints extend outside the image.
- The initial cropping orientation remains consistent throughout the keyframe sequence. When neither dimension is initially cropped, the horizontal dimension is designated as the cropped dimension.
- Zoom and both positions default to a single centered, unzoomed keyframe. Parameter sequences must have matching lengths or consist of a single value that applies throughout the sequence.
- By default, all images in a composition share the same camera movement. Individual images may override any spatial parameter and may have different keyframe counts.

## 4. Footprint manifest

- A persistent, editable `footprint_manifest.yaml` resides in the footprint output directory.
- Application and runtime configuration provide defaults for new compositions. The manifest provides composition-specific generation parameters, with optional image-specific overrides.
- Each manifest entry identifies the composition, selected layout, participating source images, and keyframe parameters. Layout and source-image information is descriptive.
- New entries are initialized automatically; existing entries are preserved.
- By default, the net zoom direction alternates between newly initialized compositions in processing order, considering existing entries and skipping compositions with no net zoom direction. Only the zoom sequence is reversed. This behavior is configurable.
- Optional relative interval weights describe temporal intent without specifying a movie frame rate or duration. Timing and other movie-specific behavior are defined separately.

## 5. Editable footprint PDFs

- Each composition has a single editable PDF displaying its source images and all keyframe footprints.
- The PDF name is derived from the first source image using the stable composition naming convention. The manifest entry and PDF share a common identifier.
- Footprint labels identify the image and keyframe using two one-based indices, such as `01-02` for the second keyframe of image 1. Related keyframes use variations of their image's assigned color.
- Existing PDFs are preserved and remain usable, including legacy single-footprint PDFs.
- The manifest is the source for generating missing PDFs. Once a PDF exists, its actual footprint geometry is authoritative for rendering.
- To regenerate a PDF from modified manifest parameters, the user deletes the existing PDF and reruns the pipeline.
- Manual PDF edits need not remain consistent with the manifest, and cells need not have matching keyframe counts. PDF-to-manifest extraction is a possible future extension, not an initial requirement.

## 6. Rendering and downstream integration

- Static export uses the middle available keyframe for each image (the later middle keyframe for even counts).
- Existing static export behavior and the export module's interface are retained.
- The complete ordered keyframe geometry is available to downstream consumers independently of the PDF or manifest mechanism.
- Full-resolution rendering and keyframe preparation are deferred until requested by a downstream consumer. Compositions are processed one at a time, without retaining full-resolution images for the entire album.
- Spatial rendering is shared by static and future animated rendering. The `fpack` module owns spatial composition and footprint management; the `movie` module owns temporal interpolation and clip encoding.
- Footprint creation and editing remain replaceable implementation mechanisms, not dependencies of other pipeline modules.

## 7. Scope

This document specifies functional requirements and architectural boundaries only. Configuration schemas, mathematical formulations, data structures, PDF processing, shared rendering refactoring, validation, and implementation milestones belong in a separate implementation design document. Movie-specific requirements belong in `movie.md`.
