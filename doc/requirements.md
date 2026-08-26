# Google Photo Sweet Synchronization Suite

## Overview

The Google Photo Sweet synchronization suite reads a directory of photos downloaded from a Google Photos album, applies selected metadata as annotations, optionally merges portrait-oriented photos into landscape composites, and creates a corresponding output directory ready to be uploaded into a new related Google Photos album.

The suite focuses on functionality that is not conveniently provided by ordinary filesystem and image-editing tools: interpreting Google Photos metadata, applying metadata-driven annotations, preserving important photo metadata, restructuring selected portrait photos for display, and preparing an upload-ready album directory.

Manual image operations such as cropping and general photo enhancement may be performed using external image tools before the photos are processed by the suite.

## High-Level Requirements

The suite will:

* Read a local directory representing a downloaded Google Photos album.
* Recognize the photos and associated Google Photos metadata in that directory.
* Extract selected metadata associated with each photo.
* Allow selected metadata values to be rendered as visible annotations on photos.
* Allow strongly portrait-oriented photos to be paired and merged into landscape composites.
* Preserve photos that require no annotation or merge as part of the output set.
* Create a complete output directory corresponding to the input album.
* Prepare output photos so they retain desired metadata when uploaded to Google Photos.
* Strip input data of extraneous information that interferes with export to other systems.
* Support creation of a new Google Photos album from the prepared output as a separate, related version of the original album.
* Produce a summary of what was processed, changed, skipped, or could not be processed.

# Functional Requirements

## 1. Input Album and Directory Handling

The suite will:

* Accept a directory containing photos downloaded from a Google Photos album.
* Identify the supported photo files within the directory.
* Identify metadata files associated with those photos.
* Associate each photo with its corresponding metadata.
* Process the photos collectively as a representation of the source Google Photos album.
* Use the current image content of each source photo, preserving any cropping, rotation, or other image modifications performed before processing.

## 2. Google Photos Metadata

### 2.1 Extracted Metadata

The suite will extract metadata associated with each photo when present, including:

* Date and time
* Title and description
* Original filename
* People
* Places
* Geographic coordinates
* Camera and image information

The extracted metadata will be available for use by annotation and output-processing functions.

The design defines the canonical metadata representation and the mappings used for supported Google Photos metadata.

## 3. Photo Annotation

The suite will:

* Allow selected metadata to be rendered as visible annotations on a photo.
* Allow annotation content to reference metadata extracted from the photo and its associated Google Photos metadata files.
* Support annotations based on information such as date, description, people, and place.
* Allow the user to select which metadata fields are included in an annotation.
* Allow the user to define annotation font properties and presentation.
* Allow the user to place an annotation in one of four image corners: `LL`, `TL`, `LR`, or `TR`.
* Apply annotation formatting and placement consistently across an album when requested.
* Produce annotated versions while retaining the underlying photo as the primary visual content.

Automatic or content-aware annotation placement is not supported.

## 4. Portrait Photo Merging

The suite will optionally merge strongly portrait-oriented photos into landscape composites.

The suite will:

* Determine portrait-merge candidates using a configurable maximum width-to-height aspect ratio.
* Preserve the existing photo order when selecting merge candidates.
* Pair qualifying portrait photos in that order.
* Merge each pair horizontally, with the first photo on the left and the second on the right.
* Preserve each image's aspect ratio while resizing both images to a common height.
* Use the greater of the two original image heights as the target height for the merged pair.
* Leave a final unmatched portrait candidate unchanged when there is an odd number of candidates.
* Leave non-candidate photos unchanged by the merge operation.
* Replace each merged pair with a single composite photo in the output photo sequence.
* Record merge-processing status for candidate, non-candidate, merged, and unmatched photos.

Portrait merging is performed after annotation, so annotations applied to the individual source photos remain visible in their respective halves of the merged composite.

## 5. Photo Metadata Preservation and Modification

The suite will:

* Carry selected metadata from the source photo and Google Photos metadata into the output photo.
* Preserve the intended photo date and time.
* Preserve descriptive information associated with the photo.
* Preserve geographic information when available.
* Preserve other selected metadata useful for maintaining the identity and context of the photo.
* Allow metadata associated with the processed photo to reflect annotation and merge processing performed by the suite.

The design defines how canonical metadata is carried through processing and written during export.

## 6. Output Album and Directory Handling

The suite will:

* Create an output directory corresponding to the source album.
* Produce output photos corresponding to the processed in-memory photo sequence.
* Include unchanged photos as necessary to create a complete representation of the album.
* Replace each merged portrait pair with one composite output photo.
* Keep the source album and processed album distinct.
* Prepare the output directory so that its photos can be uploaded together into a new Google Photos album.
* Maintain the intended chronological organization of the photos when the output album is uploaded to Google Photos.

## 7. Processing Summary and Error Reporting

The suite will provide a summary of album processing.

The summary will identify, as applicable:

* Photos discovered in the source album.
* Photos successfully processed.
* Photos annotated.
* Photos identified as portrait-merge candidates.
* Portrait photos successfully merged.
* Portrait candidates left unmatched.
* Photos copied or exported without modification.
* Photos for which processing could not be completed.
* Metadata or other information that was stripped and/or could not be processed as requested.

The summary will provide sufficient information to verify that the output album represents the intended processing of the source album.

# Design

The design document defines the implementation architecture and processing behavior corresponding to these requirements, including:

* Google Photos download and supplemental metadata structure.
* Association of photos with Google Photos metadata files.
* Identification and interpretation of available metadata fields.
* Internal canonical representation of photo metadata.
* Configuration-driven pipeline processing.
* Annotation content, formatting, and four-corner placement.
* Portrait candidate selection, pairing, resizing, and merging.
* Reading and writing embedded JPEG metadata.
* Preservation of photo dates and other metadata through Google Photos upload.
* Input and output directory organization.
* Batch processing and reporting.
* Specific data to strip from input data before export.

# Implementation

The implementation is organized as a configurable processing pipeline. The design document describes the current stages, their order, their inputs and outputs, and how they transform the shared in-memory photo collection before export.
