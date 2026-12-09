# Expected scrubbed sample (EXAMPLE DATA)

What `tools/scrub.py scrub sample-job/raw -o OUT --no-ocr` writes into `OUT/cleaned/`, plus the review a person would read.

The stand-ins (`CLIENT-A`, `SITE-1`, `PERSON-1`, `ADDRESS-1`, `JOB-1`, `PRICE-REDACTED`, and the rest) replace details the tool found. They are not a complete list of everything a person should check. The equipment table still matches the clean sample scope, so intake still produces 12 BOM lines.

`expected-review.md` is the fictional demo's review. It lists the invented originals so the report shape is visible, and it is committed on purpose. A real run writes `scrub-review.md` and `scrub-map.json` next to `cleaned/`. Those names are gitignored. Do not commit a real review or a real map. Page 2 of the sample drawing PDF is not fully read, so approve has to name it.

`--no-ocr` is part of the checked command so this folder does not change when Tesseract is or isn't installed. Omit `--no-ocr` on a machine with Tesseract and Poppler to read scanned pages locally.
