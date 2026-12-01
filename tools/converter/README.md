# Notebook converter

`python3 build.py` reads every file in the parent collection (never changing them) and regenerates the pages one level up. It removes only files listed in `manifest.json`, which the previous build wrote.

- `wl.py` reads notebook files: Mathematica 2.x and 3+ formats, and character escapes
- `boxes.py` turns notebook boxes into code text and MathML
- `graphics.py` draws stored PostScript, 2-D and 3-D vector boxes, and decodes cached bitmaps
- `build.py` writes the pages, index and report

Needs Python 3 with NumPy and Pillow, plus Ghostscript (`gs`), `pdftocairo`, `rsvg-convert` and ImageMagick (`magick`).
PostScript figures use Mathematica's own drawing routines, read at build time from a print file in `Cosmo Page F:X/waver`. Keep those `.ps` files.
