# Cell Fitting Design

## 1. Purpose

Cell fitting is the shared image-rendering operation used by both `pack`
and `vpack`.

Packing algorithms determine:

- which photos belong in a frame
- which template is used
- which photo is assigned to each cell
- the final geometry of each cell

Cell fitting determines:

> Given one photo and one target cell, how should that photo be rendered
> so that it exactly fills the cell?

Neither `pack` nor `vpack` should independently implement photo cropping,
footprint expansion, fill, or final cell scaling.

Both use the same cell-fitting operation.


## 2. Inputs

Conceptually, the cell-fitting operation receives:

```text
photo
target_ar
target_width
target_height
outer_footprint
optional inner_footprint
fill configuration
```

The target aspect ratio is:

```text
target_ar =
    target_width / target_height
```

The implementation obtains source pixels through the standard image API.

The cell-fitting operation returns an image having exactly:

```text
width  = target_width
height = target_height
```


## 3. Footprints

A photo always has an effective `outer` footprint.

It may optionally have an `inner` footprint.


### 3.1 Outer Footprint

The outer footprint defines the maximum acceptable real image content that
may be displayed.

Pixels outside the outer footprint must not be introduced merely to fit a
layout.

The outer footprint may be:

- explicitly supplied in metadata
- or, when no explicit outer footprint exists, the complete current image

The outer footprint is therefore always available to the cell-fitting
operation.


### 3.2 Optional Inner Footprint

The inner footprint represents the preferred composition.

When present:

```text
inner ⊆ outer
```

The inner footprint is the minimum region that must remain visible.

Real pixels between the inner and outer footprints may be progressively
revealed when doing so helps match the target cell aspect ratio.


### 3.3 Outer Footprint Without Inner Footprint

If no inner footprint exists, the outer footprint is treated as a fixed
composition.

The cell-fitting operation must not alter that footprint by revealing
additional real pixels.

Any aspect-ratio difference between the outer footprint and the target
cell is resolved using fill.


## 4. Source Aspect Ratio

For purposes outside the cell-fitting operation, such as template
selection, the preferred source aspect ratio is:

```text
if inner exists:
    source_ar = inner_width / inner_height

otherwise:
    source_ar = outer_width / outer_height
```

Cell fitting itself receives the final target aspect ratio after template
selection and assignment have already occurred.


## 5. Fitting With an Inner Footprint

When an inner footprint exists, fitting begins with the inner footprint.

The target aspect ratio analytically determines the minimum expansion
required.

Let:

```text
w = inner width
h = inner height

source_ar = w / h
target_ar = t
```


### 5.1 Target Is More Landscape

If:

```text
t > source_ar
```

the footprint must become wider.

Height remains fixed:

```text
new_width = t * h
```

Required horizontal expansion is:

```text
delta_width =
    new_width - w
```


### 5.2 Target Is More Portrait

If:

```text
t < source_ar
```

the footprint must become taller.

Width remains fixed:

```text
new_height = w / t
```

Required vertical expansion is:

```text
delta_height =
    new_height - h
```


### 5.3 Exact Aspect-Ratio Match

If:

```text
t == source_ar
```

no footprint expansion is required.


## 6. Expansion Policy

Expansion should preserve the visual center of the preferred inner
footprint whenever possible.

Required expansion is therefore divided equally between opposing sides.


### 6.1 Horizontal Expansion

Initially:

```text
desired_left  = delta_width / 2
desired_right = delta_width / 2
```


### 6.2 Vertical Expansion

Initially:

```text
desired_top    = delta_height / 2
desired_bottom = delta_height / 2
```


## 7. Outer-Boundary Rebalancing

The inner footprint may not be centered within the outer footprint.

One side may therefore reach the outer boundary before the other.

If one side cannot supply its desired half of the expansion:

1. use all available real pixels on that side
2. transfer the unsatisfied expansion to the opposite side
3. continue until:
   - the target aspect ratio is reached, or
   - both relevant outer boundaries are exhausted

For horizontal expansion, for example:

```text
left_available
right_available
```

are determined from the inner and outer footprint coordinates.

Conceptually:

```text
take_left =
    min(
        delta_width / 2,
        left_available
    )
```

The remainder is requested from the right.

If the right cannot provide the remainder, all available right pixels are
used and the unresolved width requirement becomes fill.

The same rule applies vertically.


## 8. Fitting Without an Inner Footprint

When no inner footprint exists:

1. use the outer footprint unchanged
2. do not expand or otherwise modify the real-pixel view
3. add fill as required to achieve `target_ar`
4. uniformly scale the result to the target cell dimensions

This gives the footprints a simple semantic meaning:

```text
outer only:
    this is the composition; preserve it

inner + outer:
    this is the preferred composition, but additional acceptable
    real content may be revealed when useful
```


## 9. Fill

Fill is used whenever the available real image content does not exactly
produce the target aspect ratio.

For a photo with an inner footprint:

1. begin with the inner footprint
2. expand using real pixels
3. prefer symmetric expansion
4. rebalance when an outer boundary is encountered
5. exhaust useful real pixels up to the outer footprint
6. fill any remaining aspect-ratio deficit

For a photo without an inner footprint:

1. preserve the outer footprint
2. use fill for the entire aspect-ratio deficit

The fill implementation may use the existing configured fill mechanisms,
including methods such as mirror-image or static fill.

Cell fitting owns this behavior.

Packing algorithms do not.


## 10. Final Scaling

After real-pixel expansion and any required fill, the intermediate image
has exactly the target cell aspect ratio.

It is then uniformly scaled to:

```text
target_width × target_height
```

Because the aspect ratios already match:

- no additional cropping is required
- no additional fill is required
- scaling is uniform in both dimensions


## 11. Responsibilities

The cell-fitting operation owns:

- interpreting inner and outer footprints
- determining the real-pixel view
- symmetric footprint expansion
- boundary rebalancing
- fill
- final scaling to exact cell dimensions

It does not own:

- grouping
- template selection
- template optimization
- photo-to-cell assignment
- frame composition


## 12. Shared Use

Both packing strategies use exactly the same cell-fitting operation.

```text
pack --------+
             |
             +--> cell_fit --> exact cell image
             |
vpack -------+
```

This guarantees that a photo assigned to the same cell geometry renders
identically regardless of which packing algorithm produced the assignment.


## 13. Implementation Order

Cell fitting should be implemented before `vpack`.

The existing `pack` algorithm provides a working environment in which the
new behavior can be tested without changing grouping or template-selection
logic.

Recommended sequence:

1. isolate existing cell rendering into the shared helper
2. verify legacy rendering with no footprint metadata
3. add outer-footprint support
4. add optional inner-footprint expansion
5. test symmetric expansion
6. test one-sided boundary exhaustion
7. test fill after outer-footprint exhaustion
8. verify exact final dimensions
9. use the completed helper unchanged from `vpack`


## 14. Design Principle

The cell-fitting rule is:

> Use the preferred composition first, reveal additional acceptable real
> pixels when permitted, use fill only for the remaining mismatch, then
> scale uniformly to the exact cell dimensions.