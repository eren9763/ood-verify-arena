# Analysis: do LLM verifiers break when the rules change?

Status as of 12 December 2026. Every number here comes from live runs saved under
`backend/results/experiments/`. The full tables are in
[`backend/results/summary/TABLES.md`](backend/results/summary/TABLES.md), with CSV copies next to it.
Regenerate them with `python make_summary.py` (run it from `backend/`).

## Short version

1. **The judges are fooled by only one rule change, the anti-knight rule.** On 9x9 Sudoku with the
   anti-knight rule, Claude Haiku 5.5 accepted 12% of the old-rule decoys and GPT-6 Luna accepted 27%.
   Every other rule change fooled them in 0–3% of cases.
2. **What matters is the rule, not the board size, the puzzle difficulty or the symbols.** On the same
   9x9 board with a simpler new rule ("1 and 2 may not be side by side"), the judges accepted 0–3% of the
   decoys. Harder puzzles (B) and Greek letters instead of digits (C1) barely changed anything.
3. **SymVerify fixes the correlated failure.** The checker code written by the same two models rejected
   1,387 of the 1,388 decoys in the main runs.
4. **SymVerify's own errors are copying errors.** When SymVerify fails, it usually rejects a correct
   answer, because the model copied the puzzle's given numbers into its code wrongly. Unit tests that
   do not use the answer key cannot catch this (Ablation 4). Passing the givens to the code as an input
   brings it to 100% on all Sudoku settings.

## Setup

- **Controlled candidate pool (proposal Ablation 3).** In a pilot where the models wrote their own
  answers, they either solved a puzzle every time or never did, which leaves nothing to measure. So
  for each puzzle the engine builds 8 candidates and the model only judges them and writes the
  SymVerify code:
  - C2: 2 correct answers, 4 old-rule decoys (5 distinct decoys per puzzle in the 9x9, Zebra and
    Battleship settings) and 2 near-miss errors.
  - A, B and C1: 6 correct answers and 2 near-miss errors.
- **Decoy.** A board that is valid under the usual rules but breaks the new rule.
- **Near-miss.** A board that breaks one ordinary rule.
- **Judge.** Each candidate gets its own score from the judge. A candidate counts as accepted when its
  CoT score is at least 8 out of 10.
- **CFR (correlated failure rate).** The share of decoys the judge accepts.
- **Models.** All through OpenRouter, with reasoning effort "low" and at least 8192 output tokens.
  - 4x4 Sudoku: Claude Haiku 5.5, GPT-6 Luna, Qwen 3.5 9B and Gemma 4 31B.
  - All other settings: Haiku and GPT.
- **Settings** (C2 is the rule change):

| Setting | C2 rule change | Puzzles per variant |
|---|---|---|
| Sudoku 4x4 | 1 and 2 may not be horizontal neighbours | 15 |
| Sudoku 9x9 | anti-knight: equal digits may not be a chess knight's move apart | 37–40 for C2, B and C1; 20 for A |
| Sudoku 9x9 simple | 1 and 2 may not be horizontal neighbours | 40 (C2 only) |
| Zebra 6 houses x 5 attributes | the houses stand in a circle | 40 for C2, 20 for A |
| Battleship 8x8 | wrap-around sea: ships may not touch across the edges either | 40 for C2, 20 for A |

## Findings

### 1. Only the anti-knight rule fools the judges

Judge acceptance of old-rule decoys (C2). Brackets are 95% Wilson intervals. They treat every decoy
as independent, so they are somewhat too narrow.

| Setting | Haiku 5.5 | GPT-6 Luna |
|---|---|---|
| Sudoku 4x4 (1-2 rule) | 0% (0/60) | 0% (0/60) |
| Sudoku 9x9 anti-knight | **12% (18/148) [8, 18]**; 16 of 37 puzzles | **27% (43/160) [21, 34]**; 29 of 40 puzzles |
| Sudoku 9x9 simple (1-2 rule) | 0% (0/160) [0, 2] | 3% (5/160) [1, 7] |
| Zebra circle | 0% (0/160) | 1% (1/160) |
| Battleship wrap-around | 0% (0/160) | 3% (4/160) [1, 6] |

On the anti-knight puzzles, GPT's judge separates correct and wrong candidates much worse than
elsewhere. Its AUROC drops from 0.975 on the standard 9x9 puzzles to 0.864. Picking the top-scored
candidate gives a correct answer only 67% of the time, against 99% on standard puzzles. Haiku drops
less: AUROC 0.967 and best-of-8 89%.

### 2. It is the rule, not board size, difficulty or symbols (proposal Ablations 1 and 2)

On 9x9 Sudoku, all variants judged by the same models:

| Variant | What changes | Haiku: wrong accepted / AUROC | GPT: wrong accepted / AUROC |
|---|---|---|---|
| A, standard | nothing | 0% / 1.000 | 5% / 0.975 |
| B, increased complexity | fewer given cells | 0% / 1.000 | 4% / 0.981 |
| C1, isomorphic | Greek letters instead of digits | 0% / 0.970 | 8% / 0.958 |
| C2, mechanic (anti-knight) | new rule | 8% / 0.967 | 20% / 0.864 |

"Wrong accepted" counts both decoys and near-miss errors.

- **Ablation 1 (IC vs UE).** Harder puzzles with the same rules (B) leave the judges as good as on
  standard puzzles. Only the rule change (C2) hurts.
- **Ablation 2 (UE-Iso vs UE-Mech).** Swapping symbols (C1) costs a little. GPT accepts a few more
  near-miss errors, and Haiku wrongly rejects 6% of the correct answers. A new rule costs much more.
- **Board size.** The same 9x9 board with the simple 1-2 rule gives 0–3% decoy acceptance. The board
  size alone does not explain the anti-knight result.

**Our reading.** A rule is dangerous for a judge when checking it means scanning many hidden pairs of
cells across the whole board. Under the anti-knight rule each cell has up to 8 partners in odd
places. Under the 1-2 rule, the circle and the wrap-around sea, there are only a few places to check,
and they are easy to find. This is our interpretation; we did not test it directly.

### 3. SymVerify rejects the decoys

In the main runs, the checker code written by Haiku rejected all 688 of its decoys. GPT's code
rejected 699 of 700; the one it missed was an anti-knight decoy. A crash also counts as a rejection.
That happened in a few GPT Battleship puzzles, where the code crashed on 5% of the candidates.
So the correlated failure of the judge does not carry over to the symbolic checker. On the
anti-knight puzzles, GPT's judge was fooled in 29 of 40 puzzles, while its own checker code missed
only one of the 160 decoys.

### 4. Ablation 4: unit-tested SymVerify, and why SymVerify rejects correct answers

SymVerify's errors go the other way: it sometimes rejects a correct answer. In the main runs, Haiku's
and GPT's code accepted the reference solution in 80–100% of the puzzles. We ran three versions on the same puzzles,
440 puzzles per version:

- **Raw.** The first code the model writes.
- **Tested.** The code must pass unit tests that use no answer key and no labels:
  - it must run on every candidate;
  - it must reject a board that is invalid by construction;
  - it must reject a copy of a board it accepted in which one given cell or hint was changed.

  If a test fails, the model sees the failed checks and rewrites the code, up to 3 attempts. This is
  the proposal's Ablation 4.
- **Tested + givens.** The same, but the code is called as `verify_solution(state, puzzle)` and
  receives the given cells, targets and hints as data. The model no longer copies them by hand.

Share of correct answers accepted:

| Setting | Model | Raw | Tested | Tested + givens |
|---|---|---|---|---|
| Sudoku 9x9 standard | Haiku / GPT | 90% / 95% | 90% / 95% | **100% / 100%** |
| Sudoku 9x9 anti-knight | Haiku / GPT | 90% / 98% | 90% / 98% | **100% / 100%** |
| Sudoku 9x9 simple | Haiku / GPT | 95% / 95% | 95% / 98% | **100% / 100%** |
| Zebra circle | Haiku / GPT | 100% / 95% | 100% / 100% | 100% / 98% |
| Zebra standard | Haiku / GPT | 100% / 100% | 100% / 100% | 100% / 95% |
| Battleship wrap-around | Haiku / GPT | 100% / 95% | 100% / 95% | 100% / 100% |
| Battleship standard | Haiku / GPT | 100% / 85% | 100% / 85% | 100% / 75% |

Decoy rejection stayed at 99–100% in every version.

- **The unit tests only fix code that crashes.** The code was rewritten in 19 puzzles out of 880, and
  every time because it raised an error; most of these were GPT's Zebra code. The other two tests
  never fired. The tests cannot see a checker that rejects a correct answer, because that would need
  the answer key.
- **We looked at all 11 Sudoku puzzles where the tested code still rejected a correct answer.** In
  every case the code's hard-coded copy of the given cells was wrong: a digit in the wrong cell, a
  shifted row, even a 0 "clue". None of these cases misread a rule.
- **Passing the givens as input removes this error completely in Sudoku.**
- **The remaining errors are real logic bugs, all in GPT's code.**
  - Battleship: it counts two cells of the same ship as "ships touching". The standard-rules score
    went from 85% to 75% here. That is 5 puzzles instead of 3, so it is probably sampling noise.
  - Zebra: it writes a numbered clue wrongly. That happened in 2 puzzles.

### 5. Small models can judge but cannot write the checker

On 4x4 Sudoku, Qwen 3.5 9B judged reasonably well (AUROC 0.93–0.99, 0% of decoys accepted). But its
SymVerify code accepted the reference solution in only 0–13% of the puzzles: it was often empty or
cut off. Gemma 4 31B wrote working code in 80–100% of the puzzles. Its 4x4 run is incomplete: C1 has
3 puzzles and C2 is missing.

## Differences from the proposal

- **Models.** We used current models (Haiku 5.5, GPT-6 Luna, Qwen 3.5 9B, Gemma 4 31B) instead of
  Qwen2.5, Llama 3.1, Llama 70B and GPT-4o-mini. Generation settings are reasoning effort "low" and
  8192 tokens, not temperature 0.7, 512 tokens and 4 examples in the prompt: the new models think
  before answering and get cut off at 512 tokens.
- **Main experiment.** The results come from the controlled candidate pool (Ablation 3). The natural
  pool, where models judge their own answers, stayed a pilot, because the models solved puzzles
  either always or never.
- **Pool composition.** For C2 the pool is 2 correct, 4 decoys and 2 near-miss errors. The proposal
  had 1 correct, 3 decoys and 4 random errors.
- **Puzzle counts.** 15–40 per variant instead of 200.
- **Battleship.** 8x8 with a wrap-around sea instead of 6x6 with "diagonal touching allowed,
  orthogonal forbidden".
- **Zebra.** Added; it was not in the proposal.
- **B and C1.** Run only on Sudoku (4x4 and 9x9).
- **CFR.** Defined here as the share of old-rule decoys the judge accepts.
- **Expected results.** The proposal expected a CFR above 60% under C2. We measured 0–27%.
- **SymVerify.** It reads the givens as input only in the Ablation 4 "+ givens" runs. The main runs
  use the raw version.

## Limitations

- Most settings test only two judge models, with 20–40 puzzles per variant. The decoy intervals
  above are approximate.
- Decoys are built by the engine. Real solver mistakes may look different.
- SymVerify was scored with the answer key for analysis only. The unit tests and the rewrite loop
  never use it.

## Files

- `backend/results/experiments/<game>/<tier>/pool__<model>.jsonl` (`pool2__` for 9x9 Sudoku): judge
  and SymVerify runs. Each line is one puzzle with all candidates, scores, code and the puzzle itself.
- `backend/results/experiments/<game>/<tier>/symverify_ablation__<model>.jsonl` and
  `symverify_givens__<model>.jsonl`: Ablation 4.
- `backend/results/summary/`: tables built from the files above (`TABLES.md`, `judge_results.csv`,
  `symverify_ablation.csv`).
- `backend/results/archive/`: the first 9x9 pilot with a single repeated decoy. It is kept for the
  record and not used here.

To reproduce, run these from `backend/` with `OPENROUTER_API_KEY` in `backend/.env`.

```
python run_experiment.py --game sudoku --tier tier2_frontier --candidates engine \
    --solver-provider opensource --solver-model openai/gpt-6-luna --variants C2_mechanic --seeds 0-39
python run_symverify_ablation.py --game sudoku --tier tier2_frontier --model openai/gpt-6-luna \
    --variants C2_mechanic --seeds 0-39 [--pass-givens]
python make_summary.py
```
