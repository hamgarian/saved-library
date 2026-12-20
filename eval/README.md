# Eval (Optional)

Evaluation helpers for search coverage, MCP agent retrieval accuracy, and pilot scoring. No personal run outputs or logs are bundled.

| File | What it tests |
|---|---|
| [`coverage_test.py`](coverage_test.py) | Automatic coverage-verdict benchmark (`found` vs `related_only` vs `probably_not_saved`) derived from whichever DB `SAVED_LIBRARY_DB` points to. |
| [`run_eval.py`](run_eval.py) | Generic MCP-only agent eval harness (defaults to [`library_eval.example.json`](library_eval.example.json)). |
| [`library_eval.example.json`](library_eval.example.json) | 4 synthetic eval questions matching `examples/sample-items.json`. |
| [`qwen_score.py`](qwen_score.py) | Compare a Modal pilot JSON output against reference breakdowns. |

## Run coverage test against the demo DB

```bash
saved-library-demo --db ./data/demo.db
SAVED_LIBRARY_DB=./data/demo.db python eval/coverage_test.py
```

Outputs (`eval/results*.json`, `eval/*.log`) are gitignored automatically.
