# Isolation and citation rules

Shared rules for every job bot: stay inside that job's folder, cite a file and page, and do not carry another job's facts. The full rules are not included in this demo.

## Client data

Before a drawing or a scope is loaded into a job folder, or sent to a cloud model, scrub it on the owner's machine with `tools/scrub.py` and have a person approve the cleaned copy. Intake and every later step use that cleaned copy only.

- The scrubber's default is offline. A local model is allowed only on a loopback address. A remote URL is refused.
- The restore map, the review, and the raw files stay on that machine. `scrub-map.json`, `scrub-review.md`, `jobs/`, and `raw-local/` are gitignored. Do not paste them into chat or commit them.
- Automatic redaction misses things (unlabeled names, logos, stamps, handwriting). Human review is required.
- The owner's employer rules still apply. This tool does not replace them.
