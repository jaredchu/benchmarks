# Thinking on and off: VAI-1.3 and DeepSeek V4.1 Flash

Measured December 29, 2026 (ICT). This compares two API deployments on a fixed set of supplied passages, not current legal advice or a general model ranking.

See the [separate output-limit experiment](LIMITS.md) for 306 additional calls at 2,048, 4,096 and 8,192 tokens. They are not part of the 2,880 main observations below.

[Visible responses](responses.jsonl) · [Read and regrade offline](../README.md#vai-comparisons-december-2026) · [Response terms](../DATA-LICENSE.md#model-responses)

## Recompute the results

Keep the [original legal suite](../2026-12-29-vai-vs-deepseek-legal/) alongside this directory. Run here with Python 3.9+ (standard library, LF checkout):

```sh
python3 -B replay.py
python3 -B -m unittest discover
```

[Replay](replay.py) checks the [CSV](measurements.csv) digest, joins each row to the original key and compares A against B on the same pass and question. No credentials, network or PDFs required. It recomputes counts from labels, not by regrading saved responses. [Study code](study.py) reconstructs request bodies and classifies new completed answers. [Live runner](live.py) is optional. No driving questions are used.

| Mode | Thinking | Ask for explanation first | V full sets /72 | F full sets /72 |
| --- | --- | --- | ---: | ---: |
| A | off | no | 0 | 15 |
| B | on | no | 19 | 68 |
| C | off | yes | 14 | 25 |
| D | on | yes | 15 | 65 |

Model identifiers returned during measurement: V: Viettel AI (`hosted_vllm/VAI-Legal-1.3.3`); F: FPT AI Factory (`DeepSeek-V4.1-Flash-1214`). The request aliases in `study.py` were `VAI-1.3` and `VN:DeepSeek-V4.1-Flash`, respectively. Streamed requests, temperature 0, 2,048 output tokens including reasoning. For each `pair` (one-based, in submission order) both providers received the same messages in parallel, one request per provider at a time. Three passes of 120 items × four modes each, interleaved within each pass. The 72 sets are 24 families repeated three times, not independent samples. No retries. Two V HTTP 401s prompted pauses and separate access checks; a stop after four consecutive cuts was relaxed for metered cuts without changing scores or token limits. No cause inferred. Pilots and probes excluded.

## Reading the CSV

- `case`, `variant`, `group` identify an original question. Each `pack` family has D (true), S (false), H (ask) variants. All three must pass in the same mode and pass number for a full set. `absent` replaces the decisive passage for D and S; both require X (missing rule). The groups have 216 and 144 observations per provider and mode respectively.
- `ok` means finished, not necessarily correct. `decision` is D/S/H/X or `format`. `source_ok` and `field_ok` compare the citation and clarification field to the key. Both must be 1 with a correct decision. C/D strip `ly_do` before this check. `strict` additionally requires `explanation_first` (nonempty string before `k`) in C/D, not a semantic grade. `pack_wrong` counts wrong decisions despite a matched source; `wrong_source_matched_then` follows those A rows into B.
- `always` counts families scored as full sets on all three passes. In `pack_AB`, `gain` and `lost` count individual items that flipped from fail to pass and pass to fail, respectively, within the same pass. `lost_cut` counts losses ending at the token limit. `reasoning_only_cuts` counts cuts with all 2,048 output tokens reported as thinking, not every cut without a visible answer.
- `cut` (length limit) and `access` (401) receive no credit, not a decision label. Blanks are unavailable or inapplicable. `matched_70` drops the two affected family/pass combinations from every mode and provider. `ms` measures elapsed request time including network. Medians include cuts except `completed_*` (ok only; p95 by nearest rank). Access errors have no time or usage in this file.
- `input` includes `cached`; `output` includes `thinking`. Estimated VND per million uncached input / cached input / output tokens: [V](https://platform.viettelai.vn/en/pricing) 1800 / 400 / 3550 assuming one credit per VND; [F](https://factory.fpt.ai/pricing?service=serverless-inference&currency=VND) 7322 / 78.45 / 31380. Rates as of measurement date. Includes cuts, excludes missing usage. Per-hit costs omitted where coverage is incomplete. Not invoices.

[Data license](../DATA-LICENSE.md) · [Code license](../LICENSE)

`triplets` gives the three pass counts; their sum is the full-set table value. `pack`, `absent` and `hits` count correct items in the two groups and overall. `pack_source` counts citation matches in `pack`; `metered` counts rows with usage.

## Optional: make fresh API measurements

This is a new run, not a replay of the original service conditions. Use macOS with Swift and PDFKit. Put the four original legal PDFs (`020.pdf`, `360.pdf`, `361.pdf`, `600.pdf`) from the [source list](../2026-12-29-vai-vs-deepseek-legal/#optional-prompt-reconstruction) in a private directory outside Git. Do not use the driving question bank. No automatic PDF downloads.

```sh
python3 -B live.py /path/to/legal-pdfs
```

The default is **offline**. It verifies the PDF hashes, reconstructs both providers' messages and checks the digest of all 1,440 ordered prompts and answer keys against the original study. It uses the measured CSV as the schedule, not as the source of new answers. Unexpected extraction or schedule differences stop the run.

**The next command costs money.** Check provider prices, terms, permissions and account-side spending limits first. Supply your own `VT_VAI13_KEY` and `FPT_DEEPSEEK_KEY` through the process environment, never as CLI arguments or tracked files. No `.env` file is read. Choose an existing private directory outside the checkout and a new file name. Example for just **one pair** (two billed requests):

```sh
python3 -B live.py /path/to/legal-pdfs --pairs 1 --budget-vnd 1000 \
  --output /path/to/private/first-pair.csv --allow-paid
```

- `--pairs N` selects the first N pairs, not a random sample. For the full study choose **1440** (2,880 requests) and set a suitable budget. At the listed rates the archived main run cost an estimated 7,943 VND (V) and 19,875 VND (F), excluding two unmetered errors. With identical token counts but no cache discount, the estimates would be 8,310 VND and 37,454 VND. Neither is a ceiling. A budget stop can leave a paid partial run without a full summary or resume option.
- Each pair is sent concurrently over HTTPS to Viettel and FPT using the [provider endpoints and stream parser](../2026-12-29-vai-vs-deepseek-legal/suite/client.py). No automatic retry or resume. Unlike the original run, no pilot, access probe, network interface pinning or manual restarts. A socket timeout is not an end-to-end deadline.
- `--budget-vnd` is an estimated limit **per provider for this invocation**, not a billing guarantee. Before sending either request the runner checks both budgets using recorded usage so far plus a conservative estimate (UTF-8 prompt bytes + 1,024 input tokens, no cache, full output and 25% margin plus rounding). Tokenization, prices and unreported charges can differ. A new invocation starts a new budget.
- The CSV contains only complete pairs, including length cuts. It never records response text or keys. HTTP or stream failure stops further pairs; **either or both calls in the failed pair may still be charged**. A new invocation starts from pair 1. Never combine partial runs as independent complete trials. Keep fresh output private. A full successful run prints a new JSON summary; `matched_70` applies only to the archived run with two 401s. New results do not replace the published dataset.
