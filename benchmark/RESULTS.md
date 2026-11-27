# Extraction benchmark

Same 15 hand-labelled cases for every provider: 5 each in Hindi, Bengali and English, one per kind:
plain · self-correction · code-mixed · missing field · contradiction (cases in `languages/*/cases.json`).

Scores count fields of the **validated** visit (what the app shows): correct / wrong / hallucinated (a value
the worker never said). *Hallucinated (confirmed)* is the safety number: an invented value that validation
accepted as confirmed. Flagged ones are shown as "check this" and asked about.

Run on a MacBook Air (Apple Silicon, 16 GB), Ollama 0.40.18 running natively, 27 Nov 2026.

## Final (current code)

| Provider | Valid output | Field accuracy | Wrong | Hallucinated (confirmed / flagged) | Latency p50 / p95 | Model memory |
|---|---|---|---|---|---|---|
| **Gemma 4 (`gemma4:latest`, 8B, Q4_K_M)** — default | 15/15 | **1.000** | 0 | **0** / 0 | 8.7 s / 10.5 s | 3.3 GB on GPU (`ollama ps`) |
| Qwen3-8B (`qwen3:8b`, thinking off) | 3/15 (12 timed out at 30 s) | 0.177 | 1 | — | 30 s / 30 s | ≈ 5.2 GB |
| Rules (demo mode, no model) | 15/15 | 0.844 | 2 | 0 / 0 | ~0 s | — |

**Decision:** Gemma 4 is the default `OLLAMA_MODEL`. It is more accurate than the rules on these cases and much
faster and more reliable than Qwen3-8B on this machine. Rules remain the zero-dependency demo and the fallback.

## How we got there (honest history)

| Change | Gemma 4 accuracy | Note |
|---|---|---|
| First run, optional-field JSON schema | 0.479 | Constrained decoding let the model omit village, counts, names and evidence |
| Every schema field required (nullable) | 0.812 | Model wrote "N/A" placeholders; validation flagged them, none confirmed |
| Placeholders treated as not said | 0.823 | Remaining errors: facility names in Devanagari/Bengali script, relation folded into the name |
| Canonical terms + "name without relation words" | 0.927 | Bengali counted numbers (নয়টা, আটটা) still read as 1 |
| Report also shown with number words as digits | 0.958 | Bengali plain and code-mixed now 8/8 |
| Stated-unknown flag, ambiguous-number rule, constrained correction paths | 1.000 | p95 rose to 16 s: every field now also carries an `unknown` flag |
| Only each entry type's own fields; shortest evidence quote; zero is a value; inflected terms canonicalised | 1.000 | p50 8.3 s, p95 12.3 s; Hindi 6–8.5 s (was 13.6–14.6 s). Generation is ~95 % of the time (~32 tok/s) |
| Hedged values ("शायद", "মনে হয়") scored below 0.5; named terms found inside phrases ("হামের টিকা") | **1.000** | Current. p50 8.7 s, p95 10.5 s |

Rejected while tuning (measured, then discarded): letting fields be `null` made Gemma return null for every Bengali
field; making `unknown` optional dropped a name. Both were faster and both lost accuracy.

## Caveats

- 15 cases is a small, hand-written set; a perfect score on it is not evidence of perfection on real speech. The rule patterns and the cases were written by the same author, so the
  rules row is optimistic for real speech.
- Transcripts here are typed text; real speech recognition errors are not included.
- Native-speaker review of the Hindi and Bengali cases is still pending.

Reproduce:

```bash
backend/.venv/bin/python benchmark/run.py --provider rules
backend/.venv/bin/python benchmark/run.py --provider ollama:gemma4:latest --provider ollama:qwen3:8b
```
