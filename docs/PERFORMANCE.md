# Stage 8 performance baseline

Measured on Windows with Docker Desktop and PostgreSQL 16 on a dedicated internal network. The benchmark seeds 5,000 synthetic entries across 365 days and uses a single sequential in-process ASGI client with real authentication and database queries. No results below establish production capacity. Run `docker compose -p finora-qa-perf -f compose.test.yml run --build --rm -e PYTHONPATH=/app:/app/tests integration python tests/benchmark_release.py`.

| Operation | Samples | p50 ms | p95 ms | p99 ms | Requests/s | Errors |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Dashboard, 30 days | 100 | 23.08 | 70.30 | 84.46 | 34.05 | 0 |
| Category report, 30 days | 100 | 19.10 | 38.60 | 53.89 | 45.19 | 0 |
| PDF export | 2 | 31.45 | — | — | 24.82 | 0 |
| XLSX export | 2 | 31.89 | — | — | 30.81 | 0 |
| CSV export | 2 | 17.95 | — | — | 53.01 | 0 |
| CSV preview, 50 rows | 20 | 18.74 | 24.08 | — | 51.57 | 0 |

Throughput is sequential request count divided by sampled elapsed time. Export timings represent small summary documents, with two repetitions per format under the rate limit. The seven-day sum used a bitmap scan on `ix_financial_transaction_period` and returned 98 matching rows. The initial isolated execution took 0.362 ms, with 18 shared buffer hits and no reads. No index migration was justified by this plan. Larger datasets and concurrent workers can change plan selection, lock duration and pool pressure.

The dashboard document-load event was 37.9 ms and 56.4 ms in two localhost Chrome navigations. These figures measure the document load event. Dashboard data readiness needs a separate measurement. The initial JS chunk is 483.64 kB (149.47 kB gzip) and the lazy cartesian chart vendor chunk is 397.15 kB (113.18 kB gzip). Chart modules are already split. No bundle refactor was made without before/after evidence.

A point-in-time `docker stats` sample showed backend 0.18% CPU and 97.86 MiB, frontend 0.00% and 12.58 MiB, PostgreSQL 0.01% and 58.62 MiB. These readings reflect a short observation window. Ollama showed 3.2 GB allocated and 100% GPU placement. The real 22-case assistant run passed, with 16 local inference calls. Grounded-request latency was 422 ms minimum, 507.5 ms median and 11.625 s on the first request after the model had unloaded. The evaluation overlapped other local work.

Production capacity testing still needs representative tenant/cardinality distributions, concurrent profiles, p95 and p99 under load, resource peaks, pool saturation and slow-query capture. The benchmark covers CSV preview and small exports. Sustained import confirmation, browser rendering percentiles and image-level vulnerability scans were outside the measured baseline.


## Stage 8.1 verification

The earlier 5,000-row benchmark remains the performance baseline. No changes were made to financial aggregation or indexes. The final frontend build reported 483.72 kB (149.49 kB gzip) for the main JS chunk. Browser timings in the QA logs use the isolated same-origin proxy and represent document events only.
