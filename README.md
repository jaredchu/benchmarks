# Benchmarks from The Lazy Developer

Code and measurements behind my [jaredchu.com](https://jaredchu.com/) posts. Each directory is named for the measurement date, not the publishing date. The article explains the tradeoffs. The code lets you check the numbers.

| Measured | Article | Code and data |
| --- | --- | --- |
| 2026-12-29 | [Bật thinking, VAI-1.3 có làm bài tốt hơn không?](https://jaredchu.com/posts/bat-thinking-vai-1-3-co-lam-bai-tot-hon-khong) | [Thinking on and off](2026-12-29-vai-thinking/) |
| 2026-12-28 to 29 | [Cho VAI-1.3 thi đúng môn sở trường](https://jaredchu.com/posts/cho-vai-1-3-thi-dung-mon-so-truong) | [Legal scenarios and driving questions](2026-12-29-vai-vs-deepseek-legal/) |
| 2026-12-22 | [Benchmark Viettel AI VAI-1.3 và DeepSeek V4.1 Flash trên FPT AI Factory](https://jaredchu.com/posts/benchmark-vai-1-3-vs-deepseek-v4-1-flash) | [Viettel AI vs FPT AI Factory](2026-12-22-vai-vs-deepseek/) |
| 2026-12-09 | [DeepSeek V4.1 Flash chạy ở Việt Nam nhanh cỡ nào?](https://jaredchu.com/posts/benchmark-deepseek-v4-1-flash) | [DeepSeek API vs FPT AI Factory](2026-12-09-deepseek-v4-1-flash/) |

## Read the answers

The [December 9, 2026 answer file](2026-12-09-deepseek-v4-1-flash/responses.jsonl) contains all 360 visible responses: 180 from the DeepSeek API and 180 from FPT AI Factory (`VN:DeepSeek-V4.1-Flash`). These AI-generated answers may contain errors or omissions and are for reference only. [Regrade both APIs](2026-12-09-deepseek-v4-1-flash/#inspect-and-regrade-both-apis) separately from replaying measurements.

### VAI comparisons, December 2026

Each pair contains one attempt from Viettel AI (`VAI-1.3`, V) and one from FPT AI Factory (`VN:DeepSeek-V4.1-Flash`, F). Use both lines of a pair to compare `answer` with `measurements.csv` in the same folder. Join on `pair` **and** `provider`, not row order. `finish` distinguishes `stop`, `length` (cut), `timeout` and `access` (HTTP 401). An empty string means no visible text. These are model responses, not reference answers. They can be wrong. [Response text is not MIT or CC BY licensed here](DATA-LICENSE.md#model-responses).

| Measured | Responses | Example |
| --- | --- | --- |
| Dec 22 | [1,248 attempts](2026-12-22-vai-vs-deepseek/responses.jsonl) | Pair 444: which rewrite kept the deadline? |
| Dec 28-29 | [1,124 attempts](2026-12-29-vai-vs-deepseek-legal/responses.jsonl) | Pair 147: where was the car at the yellow light? |
| Dec 29 | [2,880 attempts](2026-12-29-vai-thinking/responses.jsonl) | Pair 1: VAI ran out of tokens mid-sentence. |

From the repository root, Python 3.9+, no API or packages needed:

```sh
python3 -B answers.py
python3 -B -m unittest test_answers
python3 -B answers.py --view
```

The first command verifies file hashes, checks the pair mapping and compares recomputed labels or statuses with the CSV. Matching a label does not mean the answer was correct. The second runs the answer tests. The last also creates `answers.html` in the root. Open it locally to read both answers side by side in Vietnamese. Keep it next to the datasets for download links. It will not overwrite an existing file.

- Writing: check the 24 pair IDs and identical-text flags. The viewer uses the published order in `votes.csv`, not an independent reconstruction of the ballots. No new judging.
- Driving: only check IDs for the 298 pairs by default. With the [five original PDFs and dependencies](2026-12-29-vai-vs-deepseek-legal/#optional-prompt-reconstruction), run `python3 -B answers.py --pdfs /path/to/local/pdfs` on macOS to grade those too. No bank, option text or separate driving key is bundled. Correct responses can reveal individual choices.
- No pilots or private reasoning. For the 306 extra token-limit calls, only labels and measurements were retained.

## Check the numbers offline

From the checkout root, with Python 3.9+ and no packages, network or API keys:

```sh
python3 -B 2026-12-29-vai-thinking/replay.py
python3 -B 2026-12-29-vai-thinking/limits.py --report 2026-12-29-vai-thinking/supplement.csv
python3 -B -m unittest discover -s 2026-12-29-vai-thinking
python3 -B 2026-12-29-vai-vs-deepseek-legal/replay.py
python3 -B -m unittest discover -s 2026-12-29-vai-vs-deepseek-legal
python3 -B 2026-12-22-vai-vs-deepseek/replay.py
python3 -B -m unittest discover -s 2026-12-22-vai-vs-deepseek
python3 -B 2026-12-09-deepseek-v4-1-flash/replay.py
python3 -B 2026-12-09-deepseek-v4-1-flash/regrade.py
python3 -B -m unittest discover -s 2026-12-09-deepseek-v4-1-flash
```

Offline replay recomputes the result tables from a fixed, sanitized dataset. A fresh measurement is a different experiment: deployments, prices, cache state, routing and traffic can change. Live runs are optional and can incur charges. Keep credentials and new raw captures outside this checkout.

## Licenses

- Code and accompanying documentation: [MIT](LICENSE).
- Published measurement data: [CC BY 4.0](DATA-LICENSE.md). See the data notice for attribution. The response text is not included in this license or the code license.
