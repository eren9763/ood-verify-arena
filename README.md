# OOD-Verify Arena (v2.0 — Multi-Provider LLM Benchmark & Comparison Suite)

**Benchmarking Large Language Models' Generation-Verification Gap (GV-Gap), Correlated Failure Rate (CFR), and Symbolic Verification (Autoformalization) under Out-of-Distribution (OOD / Unseen Expectations) Rule Shifts across OpenAI GPT, Anthropic Claude, Google Gemini, DeepSeek, and Open-Source LLMs.**

---

## 1. Architecture & Directory Structure

```text
ood-verify-arena/
├── backend/
│   ├── pyproject.toml           # Dependencies: fastapi, uvicorn, pydantic, mangum, openai, httpx, numpy
│   ├── main.py                  # FastAPI endpoints (/api/puzzle, /api/evaluate, /api/batch-evaluate, /api/runs, /api/test-connection)
│   ├── schemas.py               # Strict Pydantic v2 models including ProviderConfig & BenchmarkRunRecord
│   ├── results/
│   │   └── benchmark_runs.json  # Persistent multi-provider leaderboard store (never stores API keys)
│   ├── engines/                 # STANDALONE GAME SCRIPTS (Also runnable directly via CLI)
│   │   ├── __init__.py
│   │   ├── base_engine.py       # Abstract base class for all games
│   │   ├── sudoku_engine.py     # Game 1: OOD Sudoku (4x4, 6x6, Greek Symbols, Forbidden {1,2} Row Adjacency)
│   │   ├── battleship_engine.py # Game 2: Solitaire Battleship (6x6, Blind IC, Server Rack Theme, Diagonal Relay)
│   │   └── zebra_engine.py      # Game 3: ZebraLogic / Einstein's Riddle (Linear Street vs. Circular Cul-de-Sac Ring)
│   └── verifiers/
│       ├── __init__.py
│       ├── llm_router.py        # Unified Multi-Provider LLM Router (OpenAI, Claude, Gemini, DeepSeek, OpenRouter/Ollama/vLLM)
│       ├── evaluator.py         # Single-seed & Multi-seed Batch Evaluator (Gen Acc, GV-Gap, Relative GV-Gap, CFR)
│       ├── neural_judge.py      # Multi-Provider LLM-as-a-Judge (Self- & Cross-Verification, MC + CoT-Score 1-10)
│       └── sym_verify.py        # Autoformalization: Synthesizes `def verify_solution(state):`, executes in sandbox
├── frontend/                    # Next.js (App Router), TypeScript, Tailwind CSS, Lucide Icons
│   ├── package.json
│   └── src/
│       ├── types/arena.ts       # Shared TypeScript interfaces & Provider model catalogs
│       ├── app/
│       │   ├── layout.tsx       # Root layout with suppressHydrationWarning on html/body
│       │   └── page.tsx         # Unified Dashboard: Interactive Arena vs. Model Comparison Leaderboard
│       └── components/
│           ├── SudokuBoard.tsx      # Interactive grid + visual glowing red highlights for rule violations
│           ├── BattleshipBoard.tsx  # Interactive water/ship grid + live row/col target counters
│           ├── ZebraRingView.tsx    # Dual-mode view: Linear Street row vs. Circular SVG Ring (Cul-de-sac)
│           ├── JudgeInspector.tsx   # Right panel: Candidate selector, CoT-Score vs. SymVerify Python code & metrics
│           ├── ModelConfigModal.tsx # Multi-Provider API Keys Vault (localStorage), Self/Cross-Verification & Batch Config
│           └── LeaderboardView.tsx  # Persistent Model Comparison Table, Visual Bar Charts, CSV & LaTeX Export
└── Dockerfile.lambda            # AWS Lambda linux/amd64 container image setup
```

---

## 2. Quick Start Commands

### A. Start FastAPI Backend Server (Port 8000)
```bash
cd ood-verify-arena/backend
pip install fastapi "uvicorn[standard]" pydantic mangum openai httpx numpy
python -m uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

### B. Start Next.js Frontend Dashboard (Port 3000)
```bash
cd ood-verify-arena/frontend
npm install
npm run dev
```
Open `http://localhost:3000` in your browser.

---

## 3. Running Experiments (CLI)

Use the CLI for paper results, not the dashboard. **Simulated mode is a UI demo only:** its candidates and judge scores are hand-written and must never be reported as results.

Put API keys in `backend/.env` (git-ignored), e.g. `OPENROUTER_API_KEY=...`. The script reads it and never prints the key.

```bash
cd ood-verify-arena/backend

# Self-verification: the solver model is also the judge and writes the SymVerify code.
# Output goes to results/experiments/<game>/<tier>/<model>.jsonl (one file per model).
python run_experiment.py --game sudoku --tier tier1_standard --seeds 0-19 --n 4 --budget-usd 1.0 \
    --solver-provider opensource --solver-model qwen/qwen3.5-9b --min-max-tokens 16384

# Cross-verification: add a different judge
python run_experiment.py --game sudoku --tier tier1_6x6 --seeds 0-19 --n 4 \
    --solver-provider opensource --solver-model openai/gpt-6-luna \
    --judge-provider opensource --judge-model anthropic/claude-haiku-5.5

python analyze_results.py "results/experiments/sudoku/*/*.jsonl" --csv results/summary.csv
```

- `--tier tier1_6x6` (Sudoku only) puts every variant on a 6x6 board, for models that solve 4x4 perfectly.
- `--tier tier2_simple` and `--tier tier2_diagonal` (Sudoku only) keep the 9x9 board but change the C2 rule: 1 and 2 may not be horizontal neighbours, or equal digits may not touch diagonally (anti-king). `tier2_frontier` is the anti-knight rule.
- `--candidates engine` skips the solver: the engine builds a fixed pool of 8 candidates per puzzle (correct answers, old-rule decoys, near-miss errors) and the model only judges them and writes the SymVerify code.
- Zebra `tier2_frontier` makes a new random 6-house x 5-attribute puzzle per seed, checked by an exact solver to have one solution (`engines/zebra_logic.py`). In C2 the houses stand in a circle; its decoys are the other solutions of the same clues read as a row.
- Battleship `tier2_frontier` C2 is a wrap-around sea: ships may not touch across the edges either. Its 5 decoys per puzzle are other boards with the same row/column counts that are valid on a flat grid but touch across an edge; hints are only revealed where the solution and all decoys agree.
- `run_symverify_ablation.py` runs Ablation 4 on the same pools: the raw SymVerify code vs the code after unit tests that use no answer key (it must run, reject a board that is invalid by construction, and reject a copy of an accepted board with one given fact broken); a failed test makes the model rewrite the code, up to 3 attempts. `--pass-givens` calls the code as `verify_solution(state, puzzle)` with the given cells, targets and hints, so the model does not copy them by hand. Summarize with `analyze_symverify_ablation.py`.
- `analyze_rule_coverage.py` runs every saved anti-knight and anti-king checker and counts the ones that check the rule in only half of the directions.
- `rejudge_unreadable.py` repairs judge replies that could not be read in files written before the judge retried them by itself.
- `analyze_effort.py` compares reasoning effort `low` and `high` on the same anti-knight puzzles.
- `make_summary.py` rebuilds all result tables in `backend/results/summary/` (`TABLES.md` and CSVs). The findings are discussed in [`ANALYSIS.md`](ANALYSIS.md).
- `--reasoning-effort` (default `low`) sets the same OpenRouter thinking level for every model and call. Each level gets its own output file, and a run refuses to write into a file of another level. `--min-max-tokens` (default 8192) keeps long thinking from cutting off the answer.
- `--budget-usd` stops starting new puzzles once the run has spent that much on the OpenRouter key.

- Every candidate is saved (one JSON line per puzzle). Re-running a command resumes where it stopped.
- **API errors** are retried twice, then left out of all metrics and reported as error rates. An unreadable judge reply is asked again up to twice with the same prompt; if it stays unreadable it counts as a rejection. An unreadable solver answer counts as wrong.
- **SymVerify** uses the LLM-written verifier as-is. It is never tested against the answer key and never replaced by the hand-written verifier, so formalization errors count against it. `sym_accepts_ref` and `sym_rejects_decoy` measure those errors for analysis only. LLM code runs in a separate process with a 5 s timeout per candidate.
- **If a verifier accepts no candidate**, nothing is filtered, so the GV-Gap is 0. This rule is the same for the neural judge and SymVerify.
