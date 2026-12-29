# DeepSeek V4.1 Flash: DeepSeek API vs FPT AI Factory

[Article in Vietnamese](https://jaredchu.com/posts/benchmark-deepseek-v4-1-flash) · Measured 9 December 2026 · Published 10 December 2026

## Reproduce the published table

From this directory run `python3 -B replay.py` (Python 3.9+, standard library). No network or keys. Run `python3 -B -m unittest` for regression tests.

The [CSV](measurements.csv) is a field-limited export of the three completed runs used for the article. One row per request, 60 per API per environment. Pair by `environment`, `round`, `case`, not by row position. `first_ms` measures the first non-whitespace visible content. `complete_ms` measures stream completion. `input_tokens` includes `cached_input_tokens`. Output and timing are reported by the respective API and measuring client. The CSV contains no response text, request identifiers, account data, IPs or credentials. The CSV can reproduce timings and estimated costs, not independently re-grade the original answers. Pilot attempts and a failed Worker run are not part of the published 360 calls. This is not a service availability estimate.

| Environment | Clock starts at | Includes |
| --- | --- | --- |
| `vn-fpt` | macOS client on FPT Telecom, Vietnam | Fresh IPv4 TCP/TLS, DNS resolved before timing |
| `sg-vpn` | Same client via a Singapore VPN | Same clock boundary, different route |
| `sin-worker` | Cloudflare Worker reporting SIN | Worker to API only, excluding client to Worker |

Compare APIs within each environment. The two API names do not establish identical checkpoints. [Worker clock limitations](https://developers.cloudflare.com/workers/runtime-apis/performance/) apply. p50 is the median, p95 is the nearest rank `ceil(0.95*n)`. Display milliseconds rounded half up. Compare unrounded paired timings for wins, ties are not wins. USD estimates use the dated `RATES` snapshot in [benchmark.py](benchmark.py), not invoice amounts or current quotes. DeepSeek uses its off-peak estimate and the `VN:` model uses the promotional rate from the article.

## Inspect and regrade the DeepSeek API answers

[responses.jsonl](responses.jsonl) contains the 180 visible answers from the DeepSeek API, including calls through the SIN Worker. These are AI-generated responses to synthetic tasks. They may contain errors or omissions and are for reference only. The 180 FPT AI Factory answers are not published. Both providers remain in the timing and cost tables.

Join each line to the CSV by `environment`, `round`, `case` **and** `provider` (`deepseek`). `answer` is the visible text as recorded by the client, not a corrected or reformatted answer. `finish` is the recorded finish reason. These are not raw streams. For example, `vn-fpt` describes a network route, not the provider.

Run `python3 -B regrade.py` in this directory. It verifies the response snapshot, checks one answer per DeepSeek API measurement and applies the original [six task checks](benchmark.py) to completed answers. Expected: **180/180**. This checks the published rule, not the quality of every possible answer. To try other grading rules, change the check in a local copy rather than editing the archive.

See the [data notice](../DATA-LICENSE.md) for the separate scope of the answer file.

## Run a new measurement (optional, billable)

[benchmark.py](benchmark.py) contains the six Vietnamese prompts, answer checks, original streaming client and provider options. The public version requires explicit interface and private file paths. It uses macOS route checks and IPv4 interface binding. It contacts Cloudflare DNS, ipinfo.io and the provider hosts during route verification, even without inference. It does not start a VPN or change system routes.

Use a private file **outside the checkout** with `DEEPSEEK_API_KEY=...` and `FPT_API_KEY=...`, one line each. Restrict it to your account. Check pricing, quotas and that FPT permits `VN:DeepSeek-V4.1-Flash` before running. The original `deepseek-flash` alias may change over time. Never commit the credential file or raw output.

```sh
# Only check the path, no inference. Set IFACE to your existing FPT interface.
python3 -B benchmark.py --check-route --network fpt-vn --interface "${IFACE:?set IFACE}"

# 120 billable calls if completed. Set KEYS and LOG to absolute file paths
# outside this checkout. The output file must not already exist.
python3 -B benchmark.py --run --network fpt-vn --interface "${IFACE:?set IFACE}" \
  --rounds 10 --seed 17 --max-tokens 128 --deepseek-effort none \
  --fpt-model 'VN:DeepSeek-V4.1-Flash' --fpt-options '{"chat_template_kwargs":{"thinking":false}}' \
  --env "${KEYS:?private credentials file}" --out "${LOG:?new private JSONL file}"
```

For Singapore, select `--network vpn-sg`, set `IFACE` to the appropriate existing `utun` interface and use a fresh output file. Each repeat shuffles six tasks, alternating which API goes first. Both use streaming and temperature 0. The CLI defaults alone are not the article protocol. Check errors, response checks and the egress recheck before interpreting a live run.

## Edge reference

[worker.mjs](worker.mjs) is the Worker measurement source for inspection, not a hosted endpoint or a turnkey deployment. It forwards a caller-supplied API authorization header to one of two fixed providers, checks a temporary access gate and expiration, and returns response text and timings. Never send a provider key to a third-party Worker. No account-specific Wrangler config, access gate, deployment logs or provisioning scripts are included. Replaying `sin-worker` does not deploy anything.

The historical Worker used compatibility date `2026-12-09` and the explicit Wrangler flag `--compatibility-flags fetch_redirect_error`. This matters because the source uses `redirect: "error"` to reject upstream redirects. Without the flag, that compatibility date rejects this option before any upstream response. The initial failed run was excluded; the 120 SIN rows come from the successful run with the flag. See [Cloudflare compatibility flags](https://developers.cloudflare.com/workers/configuration/compatibility-flags/) for `fetch_redirect_error`, enabled by default starting with compatibility date `2026-12-22`.

Worker timings surround a platform-managed fetch: the measurement did not control DNS or connection reuse. The private client that scheduled Worker calls is not included. `benchmark.py` runs only the direct paths. The Worker here is the retained local source, not a downloaded or independently byte-verified copy of the now-deleted deployment.

The [measurement data license](../DATA-LICENSE.md) is CC BY 4.0. The code and documentation use [MIT](../LICENSE).
