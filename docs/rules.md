# Isolation and citation rules

Shared rules for every job bot: stay inside that job's folder, cite a file and page, and do not carry another job's facts. The full rules are not included in this demo.

## Client data

Before a drawing or a scope is loaded into a job folder, or sent to a cloud model, run `tools/scrub.py` on the owner's machine. It helps remove client details. It does not remove everything. A person reviews the cleaned copy and approves it, and names every page that was not fully read. Intake and every later step use that cleaned copy only.

- The scrubber's default is offline. A local model is allowed only on a loopback address. A remote URL is refused.
- The restore map, the review, and the raw files stay on that machine. `scrub-map.json`, `scrub-review.md`, `scrub-pages.json`, `jobs/`, and `raw-local/` are gitignored. Do not paste them into chat or commit them. The fictional `sample-job/expected-scrubbed/expected-review.md` is example data and is committed on purpose.
- Automatic redaction misses things (unlabeled names, logos, stamps, handwriting). Human review is required. `approve` refuses until each unread page is acknowledged.
- The owner's employer rules still apply. This tool does not replace them.
