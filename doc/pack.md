# Packing Design

## 1. Purpose

The packing stage combines photos into fixed-size output frames using predefined layouts.

Packing is driven primarily by:

* photo aspect ratio
* template cell aspect ratio
* source image resolution
* target frame resolution

The goal is to allow source photos to retain useful and potentially aggressive crops while arranging compatible photos efficiently into a common output frame.

## 2. Grouping

Photos are grouped by calendar month using canonical taken time.

Packing occurs only within a group. Photos from different months are never packed together.

Every photo in a group must eventually be assigned to exactly one template.

A group may produce one or more packed frames.

## 3. Target Frame

Packing operates against an explicit target frame size.

Example:

```yaml
frame:
  width: 1600
  height: 1200
```

A large-display configuration might instead use:

```yaml
frame:
  width: 6400
  height: 4800
```

The frame aspect ratio is derived from:

```text
frame_ar = width / height
```

The target frame dimensions determine:

* final packed image resolution
* absolute dimensions of every template cell
* scaling required for each photo-to-cell assignment
* which photos are eligible for dense layouts

The same template library can therefore be used at different target resolutions.

## 4. Aspect Ratio Classification

Photo and cell aspect ratio is:

```text
AR = width / height
```

Five AR classes are used:

```text
extreme_portrait:  AR <= 0.5
portrait:          0.5 < AR <= 0.8
balanced:          0.8 < AR < 1.2
landscape:         1.2 <= AR < 2.0
extreme_landscape: AR >= 2.0
```

The same classification rules apply to both photos and template cells.

A photo is AR-compatible with a cell when their AR classes match.

## 5. Layout Templates

Layouts are defined in:

```text
conf/layouts.yaml
```

Templates contain between 1 and 6 cells.

Cell geometry is expressed as normalized coordinates relative to the target frame:

```yaml
{x: 0.0, y: 0.0, width: 0.5, height: 1.0}
```

Currently, nnly simple natural divisions are used.

* `1.0`
* `0.5`
* `0.333` / `0.334` for thirds

This may change in the future.

The geometry of a template is not distorted merely to produce a desired AR classification.

The current template library contains:

| Cells | Layouts                                                     |
| ----: | ----------------------------------------------------------- |
|     1 | full frame                                                  |
|     2 | vertical split; horizontal split                            |
|     3 | three columns; three rows; vertical split; horizontal split |
|     4 | 2×2 grid                                                    |
|     5 | three above/two below; three left/two right                 |
|     6 | 3×2 grid                                                    |

## 6. Absolute Cell Geometry

Normalized template geometry is converted to pixel coordinates using the target frame dimensions.

For example, on a `1600 × 1200` frame:

```yaml
{x: 0.5, y: 0.0, width: 0.5, height: 0.5}
```

becomes:

```text
x      = 800
y      = 0
width  = 800
height = 600
```

Cell AR is determined from these absolute dimensions.

## 7. Derived Layout Configuration

`conf/layouts.yaml` is the canonical definition of template geometry.

It contains only normalized cell geometry and does **not** contain:

* absolute pixel dimensions
* numeric cell aspect ratios
* cell AR classifications

These values cannot be canonical because they depend on the target frame dimensions selected for a particular packing run.

At the start of packing, the stage combines:

* the canonical normalized geometry from `conf/layouts.yaml`
* the configured target frame width and height
* the configured AR classification thresholds

to create a derived representation of the layouts.

For every template cell, the packing stage computes and adds:

* absolute `x`
* absolute `y`
* absolute `width`
* absolute `height`
* numeric `ar`
* AR `type`

The resulting derived layouts are used by the packing algorithm and are also written to a derived YAML file for human inspection.

### 7.1 Derivation Example

The canonical `conf/layouts.yaml` might contain:

```yaml
3:
  - name: vertical_split
    cells:
      - {x: 0.0, y: 0.0, width: 0.5, height: 1.0}
      - {x: 0.5, y: 0.0, width: 0.5, height: 0.5}
      - {x: 0.5, y: 0.5, width: 0.5, height: 0.5}
```

For a target frame of:

```yaml
frame:
  width: 1600
  height: 1200
```

the packing stage derives:

```yaml
frame:
  width: 1600
  height: 1200
  ar: 1.33

templates:
  3:
    - name: vertical_split
      cells:
        - {x: 0,   y: 0,   width: 800, height: 1200, ar: 0.67, type: portrait}
        - {x: 800, y: 0,   width: 800, height: 600,  ar: 1.33, type: landscape}
        - {x: 800, y: 600, width: 800, height: 600,  ar: 1.33, type: landscape}
```

For a `3840 × 2160` target, the same canonical geometry instead derives:

```yaml
frame:
  width: 3840
  height: 2160
  ar: 1.78

templates:
  3:
    - name: vertical_split
      cells:
        - {x: 0,    y: 0,    width: 1920, height: 2160, ar: 0.89, type: balanced}
        - {x: 1920, y: 0,    width: 1920, height: 1080, ar: 1.78, type: landscape}
        - {x: 1920, y: 1080, width: 1920, height: 1080, ar: 1.78, type: landscape}
```

Thus the normalized geometry is constant while its absolute dimensions, numeric AR values, and AR classifications are specific to the selected target frame.

### 7.2 Derived YAML Output

The packing stage writes the complete derived layout representation to a YAML file.

This file contains the computed target-specific information that is intentionally absent from `conf/layouts.yaml`.

It includes:

* target frame width and height
* target frame AR
* every canonical template and cell
* absolute cell coordinates
* absolute cell dimensions
* computed numeric cell AR
* computed cell AR classification

The derived YAML is regenerated whenever packing is run so that it describes the layouts for the currently configured target frame.

Its purpose is both operational and diagnostic. It provides a human-readable representation of exactly how the canonical layout geometry has been interpreted for a particular target matrix.

This makes it possible to review how changing the target frame affects:

* cell dimensions
* cell aspect ratios
* cell AR classifications
* photo-to-cell compatibility
* practical usefulness of individual templates

### 7.3 Source of Truth

The responsibilities of the two YAML representations are deliberately separate:

```text
conf/layouts.yaml
    canonical normalized geometry
              |
              | + target frame dimensions
              | + AR classification thresholds
              v
           pack.py
              |
              +--> derived in-memory layouts
              |      used by packing algorithm
              |
              +--> derived layouts YAML
                     written for human inspection
```

`conf/layouts.yaml` is the source of truth for template geometry.

The runtime-derived layout structure is the source of truth for target-specific cell dimensions, AR values, and AR classifications during packing.

The derived YAML is a serialized, human-readable representation of that runtime-derived information.

Numeric AR values and AR classifications must never be manually maintained in `conf/layouts.yaml`.


## 9. Cell Filling

All image scaling and cropping occurs independently at the photo-to-cell level.

Each assigned photo is transformed so that it exactly fills its absolute cell rectangle.

The operation is:

1. uniformly scale the photo while preserving its AR
2. scale sufficiently to cover the entire cell
3. crop any excess image area
4. produce an image exactly equal to the cell dimensions

The final packed frame therefore requires no additional scaling or trimming.

## 10. Crop Strategy

The initial crop strategy is balanced.

When horizontal cropping is required:

```text
crop equally from left and right
```

When vertical cropping is required:

```text
crop equally from top and bottom
```

Crop strategy should remain a separate policy within the cell-filling operation.

Future strategies may preserve one edge and crop primarily from the opposite edge. One possible strategy is to identify which border contains less image variation and preferentially remove pixels from that side.

## 11. Composition

After all photos assigned to a template have been independently filled to their exact cell dimensions:

1. create an empty image at the configured target frame size
2. place each prepared cell image at its absolute template coordinates
3. return the completed packed image

No further resizing or cropping of the completed frame occurs.

## 12. Design Principles

The packing stage follows these principles:

* AR is the primary geometric property.
* Source photos should be cropped for their own composition rather than forced toward a common final-frame AR.
* Template geometry remains simple and visually natural.
* Dense packing is used only when source resolution supports it.
* High-resolution photos should not be unnecessarily reduced merely because their AR fits a small cell.
* Target frame resolution naturally controls how aggressively photos can be packed.
* Every photo belongs to exactly one output template.
* Every template is completely populated.
* Every cell is completely filled before final composition.
* Packing behavior should be deterministic, explainable, and driven by configuration.
