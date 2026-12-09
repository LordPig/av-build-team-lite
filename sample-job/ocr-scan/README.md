# Scanned drawing (EXAMPLE DATA)

`drawing-scan-sample-conference-room.pdf` is a one-page raster of the fictional title block. It has no embedded text. A blue "EXAMPLE LOGO" plate and a red "SAMPLE STAMP" ring are separate images on the page.

OCR can read the title-block words. It does not read the logo or the stamp. The review lists the page as an image-only region, a logo, a stamp, and a title block. `approve` refuses until that page is named. The scrubber helps remove what OCR returned. A person still has to look at the picture.

```bash
python3 tools/scrub.py scrub sample-job/ocr-scan/drawing-scan-sample-conference-room.pdf \
  -o out/ocr-scrub --terms sample-job/raw/terms.txt
python3 tools/scrub.py approve out/ocr-scrub \
  --acknowledge-pages drawing-scan-sample-conference-room.pdf:1
```

Tests that need Tesseract and Poppler skip when those tools are not installed.
