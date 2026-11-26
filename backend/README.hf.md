---
title: OOD-Verify Arena API
emoji: 🛡️
colorFrom: indigo
colorTo: purple
sdk: docker
app_port: 7860
pinned: false
---

# OOD-Verify Arena — FastAPI Backend (Hugging Face Space)

Multi-Provider LLM Benchmark API for evaluating the **Generation-Verification Gap (GV-Gap)**, **Correlated Failure Rate (CFR)**, and **Symbolic Verification (Autoformalization)** under Out-of-Distribution (OOD / Unseen Expectations) rule shifts.

## Endpoints
- `GET /api/health` — Service health & supported providers
- `GET /api/puzzle?game=sudoku&variant=C2_mechanic&seed=104` — Deterministic puzzle generation
- `POST /api/evaluate` — Single-seed N-candidate evaluation (Solver + Neural Judge + SymVerify)
- `POST /api/batch-evaluate` — Multi-seed K×N benchmark & leaderboard persistence
- `GET /api/runs` & `DELETE /api/runs/{run_id}` — Leaderboard runs
- `POST /api/list-models` — Live dynamic `/models` discovery for OpenAI, Anthropic, Gemini, DeepSeek & OpenRouter
- `POST /api/test-connection` — Diagnostic provider API ping
- `POST /api/verify-manual` — Ground-truth rule check for interactive board play
