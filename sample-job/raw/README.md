# Raw sample (EXAMPLE DATA)

Invented "before" files for the local scrubber. Every client, person, site, address, phone, email, price, and job number in this folder is fictional. Manufacturer names are the same placeholders as the rest of the demo ("Example ... Co."), not a real equipment list.

`terms.txt` is the fictional local terms list the scrubber loads when you point it at this folder. A real terms list belongs in `scrub-terms.local.txt` (gitignored), not here.

Real drawings and scopes do not belong in this repository. Put them in `raw-local/` or `jobs/` (both gitignored), or keep them outside the repo. The scrubber's `scrub-map.json` and `scrub-review.md` are gitignored wherever they are written.

The cleaned result to compare against is `sample-job/expected-scrubbed/`.
