# Protocols and amendments

The files in this folder are pre-registrations. Frozen files are never edited after their freeze:
their SHA-256 values are recorded in the freeze records and checked by code before any run. A
frozen file can therefore still say "not yet experimentally executed"; this page, which is not
hashed, records what happened afterwards.

| Protocol | Status | Executed | Result |
|---|---|---|---|
| [Amendment 2 (v0.5)](amendment-v0.5-demodulation-band-selection.md): training-only demodulation band selection at 900 rpm, Paderborn real3 ([config](amendment-v0.5-config.json), [freeze record](amendment-v0.5-freeze-record.json)) | Frozen 2026-11-22 (text `34fc3dd2…`, config `1d638e67…`) | **Yes, once, 2026-12-10** (gate G6, tag `v0.5-g6-run` = `5fc3f8d`) | **H1 not supported.** [Results](../results/paderborn-real3-v0.5/README.md). One deviation found afterwards: the §9.4 exploratory diagnostic was not produced by the run (decision D-32) |
| [Amendment 2.1 (v0.5.1)](amendment-v0.5.1-g2-recording-length.md): gate G2 recording-length criteria ([config](amendment-v0.5.1-config.json), [freeze record](amendment-v0.5.1-freeze-record.json)) | Frozen 2026-12-10 (text `59b99a54…`, config `301c3bc5…`) | Yes, gate G2 passed 2026-12-10 | [G2 record](../results/paderborn-real3-v0.5/G2/README.md) |
| Amendment 3: shaft-harmonic proximity at 900 rpm (open item U7, decision D-12) | Not drafted | No | — |

Reviews of these protocols are in [`review/`](review/); the independent review of the G6 result
is in [`docs/research/reviews/`](../research/reviews/2026-12-10-v05-g6-independent-review.md).
Decisions are in the [decision register](../research/decision-register.md). The general benchmark
protocol is [`docs/benchmark-protocol.md`](../benchmark-protocol.md).
