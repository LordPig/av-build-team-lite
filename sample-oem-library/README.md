# Sample OEM library (EXAMPLE DATA)

This folder is a fictional stand-in for the shared OEM Docs library. Every manufacturer is an "Example ... Co." placeholder. Every manual is a short invented excerpt, labeled EXAMPLE DATA in the file itself. These are not real manufacturer documents.

`index.csv` is the catalog OEM Docs searches. Columns:

| Column | Meaning |
|---|---|
| make | Placeholder manufacturer |
| model | Placeholder model |
| document_type | spec sheet, user manual, install guide, programming guide, or config guide |
| title | Title Job Docs cites |
| file | Path under this folder |
| pages | Last page number in the excerpt |
| official_source | `example (demo)` on every row, so a reader can see this is not an official file |

Three models on the sample BOM are absent on purpose (EV-CAST1, EA-AMP2, EXC-TP10). Job Docs should mark those missing and ask for the official document. It should not invent a manual.

To use your own library, keep this column layout, point `tools/docs_lookup.py --index` at your index, and keep job scopes out of this folder.
