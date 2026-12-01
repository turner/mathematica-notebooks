# Recovering the Mathematica notebooks

First written 30 November 2026 as a reconnaissance note. Updated 1 December 2026, after the converter was built.

Subject: the original folder, a collection from the 1990s to 2019. The original files have only been read, never changed.

## Where things are

| What | Where |
|---|---|
| Recovered pages (start here) | [`_recovered/index.html`](../_recovered/index.html) |
| List of what could not be recovered | [`_recovered/report.html`](../_recovered/report.html) |
| Converter and its README | `_recovered/_converter` |
| This note | `_notes` |
| Reconnaissance images and test scripts (superseded) | `_notes/mathematica-notebook-recovery-support` |

## Summary

The notebooks can be recovered without Mathematica, and have been. They are plain text, with pictures stored as PostScript or compressed coordinates. The converter produced **171 web pages and 182 figures**. They are static files that open in any browser.

## What is in the collection

| Kind of file | Count | Notes |
|---|---|---|
| Mathematica 3 and later | 91 | `Notebook[{Cell[...], ...}]` |
| Mathematica 2.x | 47 | Older `(*^ ::[ ... ^*)` layout, cells marked `:[font = ...]` |
| Photoshop images | 7 | Six are named `.nb`, in `Cosmo Page F:X/waver` |
| Data files | 9 | `Cosmo Page F:X/Balloon Demo`; named `.nb` |
| Source code | 6 | `.m` and `.c` files |
| PostScript print files | 6 | `Cosmo Page F:X/waver` |
| GIF images | 5 | `Cosmo Page F:X/waver` |

That is 138 notebooks and 33 related files. Forty of the notebooks have names that don't end in `.nb`, because classic Mac files didn't need extensions. Seven are byte-for-byte copies of, or have a byte-for-byte copy in, another file. 66 notebooks have no recovered figure; their value is in text, code and formulas.

Many files use old Macintosh line endings, so tools must normalise these first. Files should be identified by content, not name.

## How the graphics are stored

| Format | How it is decoded | Figures |
|---|---|---|
| PostScript (Mathematica 2 and 3 era) | Rendered by Ghostscript with Mathematica's own drawing routines | 114 |
| `GraphicsBox` (version 6 and later) | 2D vectors; coordinates are plain text or `CompressedData["1:..."]`: base64, zlib, then a `!boR` header, a type letter (`e` real, `n` integer), dimensions and values | 45 |
| `Graphics3DBox` | Same data, projected from the stored viewpoint | 5 |
| Photoshop, GIF and print files | Converted directly | 18 |

Two findings worth remembering:

- **Drawing routines.** The `.ps` files in `Cosmo Page F:X/waver` are complete print jobs containing Mathematica 3's PostScript routines. The converter reads them at build time. **Keep those files.**
- **Cached screen pictures.** `Bitmap` is 6 bits per character, starting at `0`. `CompressedBitmap` is base64 and zlib. Both give the same thing: a `Mathematica Graphics Format` header, then bottom-up, BMP-style run-length rows with 4-byte pixels. Literal runs of odd length have one padding byte. A few pictures still decode with specks or not at all. They are used only for checking.

## Checks on the result

| Check | Result |
|---|---|
| Reading | 3,601 cells, no parse failures |
| Text | About 20,700 words compared with the pages; 388 unmatched. Those examined were web addresses, message codes and hidden duplicate forms of outputs. Not every one was traced. |
| Figures against cached screen pictures | 31 comparable; two are the blank `RenderMan/Sphere.nb` figures, and the other 29 match in content, with small differences in line weight and layout |
| Other figures | Nearly all viewed as thumbnails |
| Links | 1,247 local links, none broken |
| Search box | Code checked for valid syntax, not tried in a browser |

## What is missing or approximate

- **Saved empty:** figures in `Fractals.nb`, `Charles Loop/Turbulence.nb`, `RenderMan/utility functions/foo.nb` and `RenderMan/Sphere.nb` were saved blank. `Camera Callibration/church/location.nb` has no content.
- **Version 6+ plots:** curves and colors are the stored ones; axes and ticks are redrawn.
- **Version 6+ 3D:** shading and perspective are approximate.
- **Fonts:** Mathematica's math fonts are replaced by Courier in figures. Unusual symbols may differ.
- **Formulas:** readable, but tight in some long outputs. Code is shown as plain text, with fractions and powers written on one line.
- **Page styling:** original fonts, sizes and cell backgrounds are mostly not kept.
- **Unsaved plots:** plots that exist only as code were not redrawn.

## Corrections to the first version of this note

- It counted 100 notebooks. There are 138: it missed 38 files with no extension.
- It said `foo.nb` and `Turbulence.nb` looked fixable. Their plots were saved empty.
- `Panoramas/calculator.nb`, which failed then, is now drawn.
- `Refraction.nb` and `Transformed Sphere.nb`, not attempted then, are now drawn.

## Rebuilding

In `_recovered/_converter`, run `python3 build.py`. Needs Python 3 with NumPy and Pillow, plus Ghostscript, `pdftocairo`, `rsvg-convert` and ImageMagick. The converter skips folders beginning with `_`, including this one.

## Possible next steps

1. Redraw unsaved plots from their code, for example in Python, clearly marked as reconstructions. `RenderMan/Sphere.nb` is a good candidate.
2. Improve spacing in long formulas.
3. Finish decoding the cached pictures.

## The first contact sheet

From the reconnaissance, 30 November. It shows 113 images, before the extensionless notebooks were found; the pages in `_recovered` replace it.

![Reconnaissance contact sheet](mathematica-notebook-recovery-support/contact-sheet.png)
