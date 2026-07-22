# Submission Report — Assignment 1 — Live Translate

- **Student:** Sharmi
- **Video demo:** https://www.loom.com/share/4f65c4c9acba4646b32a2d4c3b9efb67
- **Backend target:** `http://localhost:8787`
- **Auto-graded score:** **70 / 70**  ·  manual portion: 30 pts (grader)

## Rubric

| Criterion | Type | Points | Result |
|---|---|---|---|
| Widget lights up (contract works end to end) | auto | 15/15 | translate + batch return valid shapes |
| Caching correctness (two-tier, provable, persistent) | auto | 20/20 | 2nd cached=True, faster=True, sqlite_persisted=True |
| Performance & SLA gate | auto | 15/15 | bench SLA gate PASS |
| Logging & observability | auto | 10/10 | stats_hit_rate=True, health_reports_ai=True, ai_log_file=True, trace_correlated=True |
| Service separation & correct status codes | auto | 10/10 | 400_on_bad_input=True, gateway_nests_ai_health=True |
| LLM & prompt quality (natural Mexican Spanish) | manual | —/20 | **grader** — see evidence + video |
| Deploy & docs | manual | —/10 | **grader** — see evidence + video |

## Evidence

- Sample translation (`Good morning, welcome!`): **¡Buenos días, bienvenido!**
- Cache latency: first `0 ms` → second `0 ms`
- Trace correlation (one request across both logs): ✅ yes
- Benchmark: hit p95 `12 ms`, miss p95 `0 ms`, hit rate `100%`, throughput `1831 rps`, SLA **PASS**
- Cost: `$0.000000`/miss; monthly savings from cache `$0.00`
- Deploy: `https://fde-live-translate-gateway-sharmitm.fly.dev/health` → ✅ ok
- ⚠️ Provided files changed (should be empty): `Assignment_1_Live_Translate/benchmark/sla.json     |   4 +-
 .../extension/translation-widget.js                | 175 +++++++++++++++++----
 .../widget/translation-widget.js                   | 175 +++++++++++++++++----
 3 files changed, 297 insertions(+), 57 deletions(-)`

<details><summary>Benchmark output</summary>

```
    cost per MISS (avg)         $0.000000
    @ 500,000/mo, no cache      $0.00
    @ 500,000/mo, cached        $0.00
    monthly savings from cache  $0.00
── SLA GATE ────────────────────────────────────────
    PASS  cache_hit_p95_ms         11.5 <= 60
    PASS  cache_miss_p95_ms        0.0 <= 3500
    PASS  min_cache_hit_rate_pct   100.0 >= 60
    PASS  max_error_rate_pct       0.0 <= 1.0
    PASS  min_throughput_rps       1831.3 >= 20

✅ ALL SLAs MET

Wrote /Users/sharmi/Desktop/fde-submission/Assignment_1_Live_Translate/eval/_bench.json
```
</details>
