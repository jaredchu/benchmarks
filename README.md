# Benchmarks from The Lazy Developer

Code and measurements behind my [jaredchu.com](https://jaredchu.com/) posts. Each directory is named for the measurement date, not the publishing date. The article explains the tradeoffs. The code lets you check the numbers.

| Measured | Article | Code and data |
| --- | --- | --- |
| 2026-12-29 | [Bật thinking, VAI-1.3 có làm bài tốt hơn không?](https://jaredchu.com/posts/bat-thinking-vai-1-3-co-lam-bai-tot-hon-khong) | [Thinking on and off](2026-12-29-vai-thinking/) |
| 2026-12-28 to 29 | [Cho VAI-1.3 thi đúng môn sở trường](https://jaredchu.com/posts/cho-vai-1-3-thi-dung-mon-so-truong) | [Legal scenarios and driving questions](2026-12-29-vai-vs-deepseek-legal/) |
| 2026-12-22 | [Benchmark Viettel AI VAI-1.3 và DeepSeek V4.1 Flash trên FPT AI Factory](https://jaredchu.com/posts/benchmark-vai-1-3-vs-deepseek-v4-1-flash) | [Viettel AI vs FPT AI Factory](2026-12-22-vai-vs-deepseek/) |
| 2026-12-09 | [DeepSeek V4.1 Flash chạy ở Việt Nam nhanh cỡ nào?](https://jaredchu.com/posts/benchmark-deepseek-v4-1-flash) | [DeepSeek API vs FPT AI Factory](2026-12-09-deepseek-v4-1-flash/) |

## Read the answers

The [December 9, 2026 answer file](2026-12-09-deepseek-v4-1-flash/responses.jsonl) contains all 360 visible responses: 180 from the DeepSeek API and 180 from FPT AI Factory (`VN:DeepSeek-V4.1-Flash`). These AI-generated answers may contain errors or omissions and are for reference only. [Regrade both APIs](2026-12-09-deepseek-v4-1-flash/#inspect-and-regrade-both-apis) separately from replaying measurements. The later comparisons do not include answer files. The 306 additional token-limit calls have only labels and measurements, not an answer archive.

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
