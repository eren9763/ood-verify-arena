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
