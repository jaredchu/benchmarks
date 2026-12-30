# VAI-1.3 and DeepSeek: legal scenarios and driving questions

Paired observations on December 28 and 29, 2026 (ICT). V = Viettel AI, F = DeepSeek on FPT AI Factory. This is a test of two API deployments under fixed instructions, not legal advice, a driving-test pass prediction or a ranking of model weights.

[Visible responses](responses.jsonl) · [Read and regrade offline](../README.md#vai-comparisons-december-2026) · [Response terms](../DATA-LICENSE.md#model-responses)

## Offline replay

From this directory, with Python 3.9+ and the standard library:

```sh
python3 -B replay.py
python3 -B -m unittest discover
```

[replay.py](replay.py) verifies the CSV digest, order and pairs, then prints JSON. Compare it with [results.json](results.json), a derived snapshot, not an input to replay. No keys, network, PDFs or third-party packages needed. Tested with CPython 3.9.6 and 3.14.6. The seeded legal shuffle depends on Python's random sampling implementation.

[measurements.csv](measurements.csv) contains 1,124 main observations (562 pairs) and eight metered pilot observations. Four pilot pairs use `pair=0`, `item=P1` through `P4`. Main pair numbers start at 1. Each pair has one row per provider, in actual call order. A separate first V pilot stopped before usage was available and is excluded. No raw API logs, SSE frames, bank questions or option text are included. Replay counts saved labels. For regrading use the separate answer file above.

- `arm`, `item`, `variant`: condition, legal family or chapter question number, and D/S/H input variant for legal items. The variant is **not** sent to either API. For `absent`, D/S identify the original variant but the required decision is X.
- `result`: legal decision or exam `ok`/`wrong`. Other labels: `format`, `empty`, `timeout`, `pilot`. All main failures remain in the denominator. `source_ok` and `field_ok` compare the returned citation ID and requested field with the key, even if the decision was wrong. Blank when not applicable.
- `input` includes `cached`; `output` includes metered tokens even for empty responses. Blanks mean unknown, not zero.

## Legal cases

[24 original families](suite/cases.psv), pipe-delimited, six per subject: licensing, road rules, civil registration and complaints. [Generator](suite/cases.py) and [grader](suite/scoring.py). Each family changes one field. D = true, S = false, H = ask for a specific field, X = rule missing. The prompt explicitly limits the answer to supplied passages from the enacted texts, not current law. Signs of uncertainty can cue H. A pass requires a JSON object with the exact decision `k`, integer passage ID `nguon` (0 for X) and field `hoi` (empty unless H). Extra or duplicate keys fail.

| Condition | Calls per API | V strict | F strict | V complete families | F complete families |
| --- | ---: | ---: | ---: | ---: | ---: |
| `pack`: six passages, primary | 72 | 24 | 40 | 0/24 | 3/24 |
| `focus`: decisive passage only | 72 | 29 | 46 | 0/24 | 6/24 |
| `reverse`: reverse the six passages | 72 | 25 | 42 | 0/24 | 2/24 |
| `absent`: replace decisive passage | 48 | 0 | 34 | 0/24 | 14/24 |

Primary endpoint: all **three** variants correct within a family in `pack`. Both missed at least one variant in 21 families. The 72 variants are not independent. `absent` uses only the two determinate variants per family, both requiring X. No valid X appeared in the other arms. Matrices use expected rows and observed columns, omitting zeros.

Ignoring source and field, V made 31/72 correct decisions and F 40/72; a constant D gives 24/72. V asked for the right field on 4/24 H items, F on 16/24. On the 48 determinate items, V asked unnecessarily 3 times and F 13 times.

## Driving questions

[Police source](https://congan.cantho.gov.vn/thong-tin-chuyen-de/600-cau-hoi-dung-cho-sat-hach-lai-xe-co-gioi-duong-bo-6362.html), 2025 edition, chapter I only. Omit image questions 36 and 37. Score a single digit after trimming whitespace. The 47 critical items are a subset, identified using [Appendix 3](https://xdcs.cdnchinhphu.vn/446259493575335936/2025/5/13/p3-17471089196561570642287.jpg).

| Condition | V correct | F correct |
| --- | ---: | ---: |
| `closed`: no excerpts | 143/178 | 155/178 |
| Critical, closed | 43/47 | 47/47 |
| `open`: same items, closed then supplied excerpts | 49 to 56 of 60 | 54 to 57 of 60 |
| `direct`: exclude four partially supported items | 46 to 53 of 56 | 50 to 53 of 56 |
| `rotate`: same items, original then shifted options | 48 to 47 of 60 | 52 to 55 of 60 |

For each condition, `paired_driving` in [results.json](results.json) counts questions answered correctly by both services, only V, only F or neither. In `closed`, the counts are 138, 5, 17 and 18 respectively.

[Selection and rotation](suite/exam.py): smallest SHA-256 values of `20261228:<number>` from 79 questions covered by six excerpt groups and 112 eligible for rotation, separately. The samples share 22 questions. The planned direct subset excludes 41, 57, 74 and 125. The rotation moved the correct option each time. V gained 4 and lost 5 correct answers; F gained 5 and lost 2. Closed always ran first. Each condition was observed once. Do not add these arms or infer causal effects.

## Measurement protocol and missing data

Same messages within pairs, no history, web or tools. Sequential, 281 main pairs per provider first. Streaming, temperature 0, 128 output tokens, 60 s timeout, no retries. Requested `VAI-1.3` with `enable_thinking=false` and `VN:DeepSeek-V4.1-Flash` with `thinking=false` in `chat_template_kwargs`. Observed V IDs `VAI-Legal-1.3.3` and `hosted_vllm/VAI-Legal-1.3.3`, F `DeepSeek-V4.1-Flash-1214`. No ID or usage for the timeout.

The first 285 main pairs ran December 28. After the first empty V response, the rule to count completed streams without visible text as misses was adopted for both services. Only the 277 unsent pairs ran December 29. Three V closed responses ended with `stop`, `[DONE]` and 41 reported output tokens each, but no visible answer (cause unknown). One V open request timed out. These differ from wrong choices. One V reversed legal answer failed format.

## Usage estimates, not invoices

VND per million tokens on the measurement dates, regular input / cached input / output: [V](https://platform.viettelai.vn/en/pricing) 1,800 / 400 / 3,550 assuming one credit per dong; [F](https://factory.fpt.ai/pricing?service=serverless-inference&currency=VND) 7,322 / 78.45 / 31,380. Apply to `input - cached`, `cached` and `output`, sum and divide by one million. `vnd_regular_known` reprices the same usage without cache discounts. No inference about latency or cache lifetime.

| Main calls only | Metered | Cached / input | Estimated VND |
| --- | ---: | ---: | ---: |
| V | 561/562 | 69,888 / 507,855 | 841.63 |
| F | 562/562 | 418,560 / 584,924 | 1,410.49 |

Including metered pilots: V 853.09, F 1,435.80. The local budget reserved an additional 8 VND for the earlier V pilot and 27 VND for the V timeout. These are conservative allowances without a cache discount, not measured charges. Both are excluded from the usage estimates. Taxes and wallet deductions not verified. The shared-prefix `pack` alone had 9,088 / 109,573 and 120,320 / 135,592 cached input tokens respectively.

## Optional prompt reconstruction

Not needed for replay. Use your own permitted local copies in a folder **outside the checkout**. The files are not downloaded by the scripts. See [rebuild.py](rebuild.py) for SHA-256 pins. Keep the original bytes and name the files as follows:

- `020.pdf`: [02/2011/QH13](https://congbaocdn.chinhphu.vn/CongBaoCP/VanBan/2011/11/1007/9566-1-2012163-164-022011qh13pdf)
- `360.pdf`: [36/2024/QH15, part 1](https://congbaocdn.chinhphu.vn/CongBaoCP/VanBan/2024/6/42555/51486-1-2024977-97836-2024-qh15.pdf)
- `361.pdf`: [36/2024/QH15, part 2](https://congbaocdn.chinhphu.vn/CongBaoCP/VanBan/2024/6/42555/51422-1-2024979-98036-2024-qh15.pdf)
- `600.pdf`: [60/2014/QH13 (civil registration, not the exam bank)](https://congbaocdn.chinhphu.vn/CongBaoCP/VanBan/2014/11/5264/10513-1-201411651166-602014qh13pdf)
- `cantho.pdf`: [driving question bank](https://congan.cantho.gov.vn/uploads/news/2026_04/600-cau-hoi-sat-hach.pdf)

On macOS with Swift, PDFKit and PyMuPDF (tested with Python 3.14.6 and PyMuPDF 2.2):

```sh
python3 -B rebuild.py /path/to/local/pdfs
```

This verifies the input hashes, extracts passages by PDFKit line range, reads first-line option underlines from PDF drawings and checks aggregate digests of all 562 ordered message arrays and reference keys. Layout differences can cause a mismatch. The original extraction was also checked against rendered pixels; this optional reconstruction uses only the drawing-based method. It prints a count, not the bank. `rebuild(directory)` takes a `pathlib.Path` and returns jobs in memory, without pilots.

[suite/client.py](suite/client.py) is an adapted single-request macOS reference. `request_body(provider, job)` is offline. Calling `measure(job, provider, key=..., interface=..., allow_paid=True)` **can cost money** and requires your own account, a dedicated process and an explicit interface. It returns private text. No bulk runner, CLI for paid requests, key discovery, original budget controls or automatic logging. Check prices and permissions before measuring again. Never store keys or raw outputs here.

[Data terms](../DATA-LICENSE.md) · [Code and documentation](../LICENSE)
