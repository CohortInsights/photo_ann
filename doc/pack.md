# Packing Design

## 1. Purpose

The packing stage transforms the pipeline photo collection into a uniform
sequence of fixed-size output frames.

`pack` is the orchestration layer for all photo packing.

It supports two assignment strategies:

1. explicitly grouped photos are delegated to `vpack`
2. otherwise, the existing automatic greedy packing algorithm is used

Both assignment strategies ultimately use the same shared cell-fitting
implementation defined in `cell_fit.md`.

The overall architecture is:

```text
photos
  |
  v
pack
  |
  +-- explicitly grouped?
  |       |
  |       +-- yes --> vpack
  |       |
  |       +-- no ---> automatic pack assignment
  |
  v
shared cell fitting
  |
  v
frame composition
```

After packing completes, every photo in the pipeline has exactly the
configured target frame dimensions.


## 2. Pipeline Interface

The packing stage conforms to the standard pipeline module interface:

```python
def process(
    context: dict,
    config: dict
) -> None:
```

The input photo collection is:

```python
context["photos"]
```

Packing is a collection-level transformation.

The stage consumes existing logical photo records and replaces them with
new logical photo records representing completed packed frames.

For each completed template:

1. determine the template and photo-to-cell assignment
2. fit each assigned photo to its cell using the shared cell-fitting logic
3. compose the completed cells into a new in-memory frame
4. create a logical photo record for that frame
5. replace the consumed source records with the resulting packed records

All image access and replacement uses the standard image API.

The stage does not write processed images to disk.

Final file creation remains the responsibility of the export stage.


## 3. Packed Photo Date

A packed frame inherits its canonical capture time from the earliest
source photo assigned to that frame:

```text
packed taken_time =
    minimum taken_time of all source photos
```

The resulting value is stored as:

```text
metadata.canonical.photo.taken_time
```

This allows packed frames to participate in downstream chronological
processing in the same manner as ordinary photos.


## 4. Stage Postcondition

After packing completes, every logical photo in:

```python
context["photos"]
```

represents exactly one completed output frame.

Every resulting image has exactly:

```text
image width  = frame.width
image height = frame.height
```

Downstream pipeline stages may therefore assume uniform image dimensions.


## 5. Explicit and Automatic Groups

`pack` distinguishes explicitly assigned photo groups from photos requiring
automatic packing.


### 5.1 Explicit Groups

An explicit group represents user intent that the specified photos should
appear together.

Such a group is delegated to `vpack`.

`vpack` determines:

- which `n`-cell template should be used
- how its movable borders should be tuned
- which photo is assigned to each cell

The explicit grouping itself is never changed.


### 5.2 Automatically Packed Photos

Photos not belonging to an explicit group use the existing `pack`
algorithm.

The automatic algorithm determines both:

- which photos should appear together
- which static template should contain them

This preserves the existing successful automatic packing behavior.


## 6. Automatic Grouping

For photos not explicitly grouped, automatic grouping may occur by
calendar month using canonical taken time.

Photos from different groups are not automatically packed together.

A group may produce one or more packed frames.

Every source photo must eventually be assigned to exactly one template.

Photo order within an automatic group is not important for template
fitting.


## 7. Target Frame

Packing operates against an explicit target frame size.

Examples:

```yaml
frame:
  width: 1600
  height: 1200
```

```yaml
frame:
  width: 6400
  height: 4800
```

```yaml
frame:
  width: 3840
  height: 2160
```

The frame aspect ratio is:

```text
frame_ar =
    frame.width / frame.height
```

Target frame dimensions determine:

- final packed image resolution
- absolute template cell dimensions
- cell aspect ratios
- cell AR classifications
- scaling requirements
- automatic packing density


## 8. Aspect Ratio Classification

Aspect ratio is:

```text
AR =
    width / height
```

The configured AR classes are shared by automatic source-photo matching
and derived template cells.

For example:

```text
extreme_portrait
portrait
balanced
landscape
extreme_landscape
```

The exact configured thresholds remain application configuration.

A photo is AR-compatible with a cell when their classes match.


## 9. Preferred Photo Geometry

Automatic matching should use the same preferred footprint semantics
defined in `cell_fit.md`.

For a photo having an inner footprint:

```text
preferred geometry = inner footprint
```

Otherwise:

```text
preferred geometry = outer footprint
```

If no explicit outer footprint exists, the complete current source image
acts as the effective outer footprint.

Thus `pack` and `vpack` evaluate the same preferred photo geometry even
though they use different assignment algorithms.


## 10. Static Layout Configuration

Static layout geometry is stored in layout YAML.

Layout configuration contains normalized geometry rather than target
pixel dimensions.

A cell is represented conceptually as:

```yaml
{x: 0.0, y: 0.0, width: 0.5, height: 1.0}
```

Static layouts do not hard-code target-specific values such as:

- absolute dimensions
- runtime numeric AR
- runtime AR classification

These are derived for the selected target frame.


## 11. Derived Layout Configuration

At runtime, normalized template geometry is combined with the target frame
dimensions.

For each cell, the derived representation contains:

- absolute `x`
- absolute `y`
- absolute `width`
- absolute `height`
- numeric AR
- AR classification

For example:

```text
cell_ar =
    cell_width / cell_height
```

A diagnostic YAML representation may be emitted for inspection, but the
in-memory derived structure remains authoritative.


## 12. Absolute Cell Geometry

Normalized coordinates are converted to exact target-frame pixels.

For example, on a:

```text
1600 × 1200
```

frame:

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

The resulting cell AR is:

```text
800 / 600 = 1.3333
```


## 13. Automatic Photo-to-Cell Eligibility

The automatic `pack` algorithm determines whether a photo is a reasonable
candidate for a particular cell.

Eligibility may include:

- compatible preferred AR class
- acceptable scaling
- unused state

The preferred photo geometry is defined using the footprint rules in
`cell_fit.md`.


## 14. Scaling Eligibility

The automatic algorithm may reject assignments that would require
undesirable scaling.

The existing configured minimum-scaling policy remains part of automatic
template matching.

This eligibility test determines whether an assignment should occur.

It is separate from the actual rendering of a selected assignment, which
is performed by `cell_fit`.


## 15. Effect of Target Resolution on Packing Density

Target frame resolution naturally affects automatic packing density.

Higher-count templates contain smaller cells.

Depending on the configured scaling policy, some source photos may not be
eligible for those cells.

At larger target resolutions, the same normalized templates produce larger
cells and more photos may become eligible for dense layouts.

This behavior remains intentional.


## 16. Automatic Template Selection

For non-explicit groups, packing uses the existing deterministic greedy
algorithm.

Templates are considered from highest useful cell count downward.

For a particular cell count, configured templates are evaluated for
complete population.

A template is accepted only when every cell can be assigned an eligible
unused source photo.

When a template is selected:

1. assign source photos to all cells
2. mark those photos used
3. create one output-frame assignment
4. continue with the remaining source photos

Templates are never partially populated.

The automatic policy remains:

> At each step, choose the largest template that can be completely
> populated by currently unused eligible photos.


## 17. Automatic Cell Assignment

For automatic packing, source sequence within the group is not inherently
important to template fitting.

The matcher may select any unused photos satisfying the template's
eligibility constraints.

Once assigned, a photo is unavailable to subsequent automatic template
assignments within that group.


## 18. Shared Cell Fitting

Neither automatic `pack` assignment nor `vpack` performs its own final
photo-to-cell image transformation.

After assignment, every cell is rendered using the common operation
defined in:

```text
cell_fit.md
```

Conceptually:

```text
photo
target AR
target cell dimensions
outer footprint
optional inner footprint
       |
       v
    cell_fit
       |
       v
exact cell image
```

This ensures that footprint behavior is identical regardless of how the
template assignment was obtained.


## 19. Footprint-Aware Rendering

`pack` benefits from inner and outer footprints exactly as `vpack` does.

If an inner footprint exists, cell fitting may reveal additional real
pixels from the outer footprint before resorting to fill.

If no inner footprint exists, the outer footprint is preserved and fill
is used for any AR mismatch.

These rules belong entirely to `cell_fit.md`.

They must not be duplicated in `pack`.


## 20. Frame Composition

Once all assigned photos have independently been fitted to their exact
cell dimensions:

1. create an empty image at the configured target frame size
2. place each fitted cell image at its absolute template coordinates
3. apply configured cell borders if applicable
4. set the completed packed frame as the image state of the new logical
   photo record

No further geometry correction should be required after composition.


## 21. Relationship Between pack and vpack

`pack` and `vpack` solve different assignment problems but share the same
rendering path.

```text
                 +--> automatic assignment --+
                 |                           |
photos --> pack -+                           +--> cell_fit --> composition
                 |                           |
                 +--> vpack assignment ------+
```

The distinction is:

> Automatic `pack` finds groups of photos that fit static templates.

> `vpack` tunes templates to fit groups that have already been explicitly
> defined.

After assignment, there is no distinction.


## 22. Configuration Responsibilities

Configuration is divided into separate concerns.


### Layout Configuration

Contains reusable normalized template geometry.


### Pack Configuration

Contains automatic packing behavior such as:

- grouping strategy
- AR thresholds
- minimum scaling
- target frame dimensions


### vpack Configuration

Contains adaptive-template behavior such as:

- border-search step
- border movement limits
- any convergence parameters


### Cell-Fit Configuration

Contains image-fitting behavior such as:

- fill method
- fill parameters
- footprint-related rendering policy


## 23. Design Principles

The packing system follows these principles:

- `pack` is the orchestration layer.
- Explicitly grouped photos are delegated to `vpack`.
- Ungrouped photos continue through the existing automatic algorithm.
- `pack` and `vpack` share exactly the same cell-fitting implementation.
- Inner and outer footprint semantics are shared by both paths.
- Template assignment is separate from image rendering.
- Static template configuration describes geometry.
- Target frame dimensions determine runtime cell geometry.
- Automatic packing remains deterministic and explainable.
- Explicit grouping intent is preserved.
- Every source photo belongs to exactly one output frame.
- Every selected template is completely populated.
- Every cell is exactly filled before frame composition.
- Every completed frame has exactly the target dimensions.
- All image access and replacement uses the standard image API.
- Transformations occur in memory.
- Final disk output remains the responsibility of export.