# Extraction benchmark

Same 15 hand-labelled cases for every provider: 5 each in Hindi, Bengali and English, one per kind:
plain · self-correction · code-mixed · missing field · contradiction (cases in `languages/*/cases.json`).

Scores count fields of the **validated** visit (what the app shows): correct / wrong / hallucinated
(a value the worker never said). `hallucinated_raw` counts what the model produced before server-side validation.

| Provider | Valid output | Field accuracy | Wrong | Hallucinated (after validation) | Hallucinated (raw) | Latency p50 / p95 | Peak Ollama RSS |
|---|---|---|---|---|---|---|---|
| rules (demo mode) | 15/15 | 0.844 | 2 | 0 | 0 | ~0 s | — |
| ollama: qwen3:8b | _not run yet — Ollama not installed on the build machine_ | | | | | | |
| ollama: gemma4:e4b | _not run yet_ | | | | | | |

**Caveat on the rules row:** the rule patterns and these cases were written by the same author, so the rules
score is optimistic for real speech. It fails on Bengali vaccine names with case endings (পোলিওর, হামের) and on
romanised Hinglish in English mode, which is exactly where a language model should help.

Reproduce:

```bash
backend/.venv/bin/python benchmark/run.py --provider rules
# with Ollama running natively on the Mac and both models pulled:
backend/.venv/bin/python benchmark/run.py --provider ollama:qwen3:8b --provider ollama:gemma4:e4b
```

Decision rule: highest field accuracy with zero raw name hallucinations wins; if within 0.03, prefer lower p95 latency
and lower memory. The default `OLLAMA_MODEL` is set from this table once it is filled in.
