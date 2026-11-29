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

```bash
cd ood-verify-arena/backend
export OPENROUTER_API_KEY=...   # or OPENAI_API_KEY, ANTHROPIC_API_KEY, GEMINI_API_KEY, DEEPSEEK_API_KEY

# Self-verification: the solver model is also the judge and writes the SymVerify code
python run_experiment.py --game sudoku --seeds 0-19 \
    --solver-provider opensource --solver-model qwen/qwen-2.5-7b-instruct \
    --out results/experiments/sudoku_qwen7b_self.jsonl

# Cross-verification: add a different judge
python run_experiment.py --game sudoku --seeds 0-19 \
    --solver-provider opensource --solver-model qwen/qwen-2.5-7b-instruct \
    --judge-provider opensource --judge-model meta-llama/llama-3.1-70b-instruct \
    --out results/experiments/sudoku_qwen7b_llama70b.jsonl

python analyze_results.py "results/experiments/*.jsonl" --csv results/summary.csv
```

- Every candidate is saved (one JSON line per puzzle). Re-running a command resumes where it stopped.
- **API errors** are retried twice, then left out of all metrics and reported as error rates. An unreadable model answer counts as wrong.
- **SymVerify** uses the LLM-written verifier as-is. It is never tested against the answer key and never replaced by the hand-written verifier, so formalization errors count against it. `sym_accepts_ref` and `sym_rejects_decoy` measure those errors for analysis only. LLM code runs in a separate process with a 5 s timeout per candidate.
- **If a verifier accepts no candidate**, nothing is filtered, so the GV-Gap is 0. This rule is the same for the neural judge and SymVerify.
