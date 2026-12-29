# Mode B: a separate output-limit experiment

Run `python3 -B limits.py --report supplement.csv` from this directory for the [306 published observations](supplement.csv). No credentials, network or PDFs required. Check the file separately (SHA-256, LF checkout): `2618e879dce05d3c170b6adc0e9f41758db6f58d90f95f6bc9d962e2a515fc9a`. [Data license](../DATA-LICENSE.md).

| Output limit | V hits /51 | V cuts | F hits /51 | F cuts |
| --- | ---: | ---: | ---: | ---: |
| 2,048 | 9 | 41 | 39 | 11 |
| 4,096 | 26 | 17 | 43 | 7 |
| 8,192 | 30 | 7 | 48 | 3 |

V = Viettel AI, F = DeepSeek on FPT. See [field definitions and prices](README.md#reading-the-csv). At 8,192 tokens, V had 14 completed but incorrect decisions and F passed all 48 completed answers.

Select the union of questions cut in all three original B passes for at least one provider (16 V, 4 F, overlap 3). Seven pack and ten absent questions. Not a random sample, 17 distinct questions, not 51 independent questions or complete families. Do not replace the main observations or infer full-study effects. New calls from scratch, not continuations. At each of 2,048, 4,096 and 8,192 output tokens including reasoning, report three-field hits, cuts, thinking-token medians, estimated VND and median elapsed time including cuts. A stopped but invalid/empty answer is not a hit. Missing-rule cases have a common expected decision; also inspect the two groups separately.

Same mode B messages and scorer, paired requests in parallel with one outstanding per provider. Three passes; each pass shuffles all 51 question/limit combinations (Python 3.14, seed 20261229). Bring the first 8,192 pair to the start of pass one to test acceptance, counted once. An early stop does not establish the maximum available. Abort on a length finish below the requested cap, provider error, model outside the original allowlist, or missing thinking usage. No automatic retries. Output is sanitized labels and counts, not text. HTTP and socket timeouts are not a total deadline.

From this directory, use `python3 limits.py --pdfs /private/pdf-directory` for offline verification with the same four PDFs as [the original run](README.md), and `python3 limits.py --report /private/complete.csv` to summarize a full supplement. The report checks the plan, not file authenticity. Keep generated results outside Git. The [original live instructions](README.md) apply for credentials and prices. New paid runs additionally need macOS, `--allow-paid --interface IFACE --budget-vnd N --output /private/new.csv` with the current approved IPv4 interface, positive estimated VND per provider and a new destination. Budgets reset per invocation. Before each send use the full output cap plus UTF-8 message bytes + 1,024 for input, no cache discount and 25% margin with upward rounding and one extra VND. Settle against usage with the same buffer. This is an estimate, not a billing guarantee. A stop may leave a partial run with unrecorded charges for both providers. Do not retry or merge partial runs.
