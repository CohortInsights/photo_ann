# vpack Design

## 1. Purpose

`vpack` provides adaptive template fitting for photo groups that have
already been explicitly defined.

It does not replace `pack`.

Instead, `pack` acts as the orchestration layer and delegates explicitly
grouped photos to `vpack`.

Conceptually:

```text
pack
 |
 +-- explicitly grouped --> vpack
 |
 +-- otherwise ----------> normal pack assignment
```

Both paths ultimately use the same shared cell-fitting implementation
defined in `cell_fit.md`.

The responsibility of `vpack` is therefore limited to:

> Given a fixed group of `n` photos, determine the template geometry and
> photo-to-cell assignment that best accommodates that group.


## 2. Explicit Grouping Is Authoritative

When `vpack` receives a group, membership in that group has already been
decided.

`vpack` does not:

- add photos to the group
- remove photos from the group
- split the group
- search for alternative photos

Its job is to adapt a template to those photos.

This contrasts with normal `pack`, which chooses photos that naturally fit
available static templates.


## 3. Preferred Photo Aspect Ratio

Each photo has an outer footprint and may have an optional inner footprint.

The detailed semantics and rendering behavior of these footprints are
defined in `cell_fit.md`.

For template optimization, `vpack` needs only one preferred source aspect
ratio for each photo.

If an inner footprint exists:

```text
source_ar =
    inner_width / inner_height
```

Otherwise:

```text
source_ar =
    outer_width / outer_height
```

The resulting source aspect ratios are sorted:

```text
source_ars = sorted(source_ars)
```

This array remains constant while a candidate template is optimized.


## 4. Candidate Templates

For a group containing `n` photos, every template containing exactly `n`
cells is considered.

For example, candidate templates for three photos may include:

- three columns
- three rows
- vertical split
- horizontal split

No template needs to be selected before optimization.

Every candidate is independently optimized.

The final winner is the candidate having the lowest optimized matching
cost.


## 5. Target Aspect Ratios

For a particular candidate template, each cell has a target aspect ratio:

```text
target_ar =
    cell_width / cell_height
```

Whenever template geometry changes, all target aspect ratios are
recalculated.

The target aspect ratio array is then sorted:

```text
target_ars = sorted(target_ars)
```

Sorting is part of the cost calculation itself.

Thus photo-to-cell correspondence may change naturally as template
geometry changes.


## 6. Cost Function

Template quality is measured using sum of squared errors:

```text
SSE =
    Σ (source_ar[i] - target_ar[i])²
```

where both arrays are ordered.

Equivalently:

```python
cost = sum(
    (source - target) ** 2
    for source, target
    in zip(
        sorted(source_ars),
        sorted(target_ars),
    )
)
```

The absolute magnitude of SSE matters only for comparing candidate
geometries for the same group.

The candidate with the lowest final SSE wins.


## 7. Template Optimization

Templates may define movable borders.

Moving a border changes one or more cell geometries and therefore changes
one or more target aspect ratios.

For every candidate movement:

1. move the selected border
2. recalculate template geometry
3. recalculate all target aspect ratios
4. sort the target aspect ratios
5. calculate SSE
6. retain the new position if SSE improves

A simple coordinate or grid search is sufficient.

A sophisticated optimizer is intentionally unnecessary.


## 8. Primitive Search Strategy

An initial implementation may test a border using positions such as:

```text
current
current - 0.05
current + 0.05
```

subject to the border's allowed range.

The best position is retained.

The process then moves to the next border.

Complete passes are repeated until no border movement improves SSE.

Optional refinement may use progressively smaller steps such as:

```text
0.05
0.02
0.01
```

The search remains deterministic and easy to inspect.


## 9. Border Movement Limits

Border movement is bounded so that optimization tunes a template rather
than changing its topology.

Borders must never switch places.


### 9.1 Example: Three Columns

A three-column template begins approximately at:

```text
p1 = 0.3333
p2 = 0.6667
```

The nominal cell width is approximately:

```text
0.3333
```

Each border may move by no more than one-half of that nominal width:

```text
maximum_shift =
    0.3333 / 2
    = 0.1667
```

Therefore:

```text
0.1667 <= p1 <= 0.5000
0.5000 <= p2 <= 0.8333
```

A small minimum cell width or epsilon prevents the borders from actually
coinciding.


### 9.2 General Rule

A border's movement should be limited to approximately one-half of the
distance toward its neighboring nominal borders.

This guarantees that:

- borders remain ordered
- cells remain meaningful
- the template retains its identity
- optimization cannot transform one topology into another


## 10. Optimizing All Candidates

Candidate selection occurs after optimization, not before it.

For every template having `n` cells:

```text
native template
      |
      v
optimize allowed borders
      |
      v
record optimized SSE
```

After every candidate has been optimized:

```text
winning template =
    candidate with minimum optimized SSE
```

This allows a template that begins with a somewhat poorer match to win if
its geometry is more adaptable.


## 11. Result

For the winning template, `vpack` returns enough information for normal
frame rendering:

- selected template
- optimized border positions
- final cell geometry
- final cell aspect ratios
- photo-to-cell assignment
- final SSE

`vpack` does not render or independently fit the source images.


## 12. Photo-to-Cell Assignment

Because the source and target AR arrays are ordered during optimization,
the ordered correspondence determines the photo-to-cell assignment.

If two cell ARs cross while a border moves, sorting naturally permits the
corresponding photo assignment to swap.

No fixed cell identity needs to be preserved during optimization.


## 13. Rendering

After `vpack` determines the winning template and assignment, control
returns to the common packing/rendering path.

For each assigned cell:

```text
photo
target cell AR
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

The details of footprint expansion, fill, and scaling are defined entirely
in `cell_fit.md`.


## 14. Responsibilities

`vpack` owns:

- accepting an explicitly defined photo group
- determining preferred source ARs
- evaluating every template for `n`
- optimizing movable template borders
- minimizing ordered AR SSE
- selecting the winning template
- determining final photo-to-cell assignment

`vpack` does not own:

- automatic grouping
- cell image rendering
- footprint expansion
- fill
- image scaling
- final frame composition


## 15. Relationship to pack

`vpack` is a specialized assignment strategy used by `pack`.

The distinction is:

> `pack` chooses which unassigned photos naturally fit templates.

> `vpack` adapts a template to photos that have already been explicitly
> grouped.

Once assignment is complete, both paths are identical.


## 16. Design Principle

The core `vpack` principle is:

> Optimize the template; do not optimize the photos.

The only search variables are template geometry.

Once the winning geometry and assignment are known, photo rendering is
deterministic and delegated to `cell_fit`.