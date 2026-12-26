# Analysis: do LLM verifiers break when the rules change?

Status as of 26 December 2026. Every number here comes from live runs saved under
`backend/results/experiments/`. The full tables are in
[`backend/results/summary/TABLES.md`](backend/results/summary/TABLES.md), with CSV copies next to it.
Regenerate them with `python make_summary.py` (run it from `backend/`).

## Short version

1. **One rule change fools all four judges: the anti-knight rule on 9x9 Sudoku.** At low reasoning effort,
   GPT-6 Luna accepted 27% of the old-rule decoys, Qwen 4 35B 12%, Claude Haiku 5.5 11% and Mistral 5
   Flash 5%.
2. **More thinking fixes most of this.** At high reasoning effort the four judges accepted 1–4%. Judging a
   puzzle then costs 6 to 9 times as much as writing its checker code.
3. **How often other rules fool a judge depends on the model.** Haiku was fooled by nothing else. Qwen
   accepted some decoys in every setting, even 13% on 4x4 Sudoku with a very simple new rule.
4. **Harder puzzles and new symbols matter much less than a new rule.** Fewer given cells (B) and Greek
   letters (C1) barely changed the judges.
5. **SymVerify removes almost all of the correlated failure.** The checker code of the four models
   rejected 3,428 of 3,440 decoys. The judges of the same models accepted 162 of them.
6. **But the checker code can have a blind spot too.** Qwen's anti-knight code looked at only half of the
   knight's moves in 22–50% of the puzzles. Our unit tests do not catch this, and more thinking did not
   fix it.
7. **SymVerify's other main error is copying.** In the Sudoku part of Ablation 4, every correct answer that
   the tested code still rejected was rejected because a given number was copied wrongly into the code.
   Passing the givens as an input fixes this.

## Setup

- **Controlled candidate pool (proposal Ablation 3).** In a pilot where the models wrote their own
  answers, they either solved a puzzle every time or never did, which leaves nothing to measure. So
  for each puzzle the engine builds 8 candidates and the model only judges them and writes the
  SymVerify code:
  - C2: 2 correct answers, 4 old-rule decoys (5 distinct decoys per puzzle in the 9x9, Zebra and
    Battleship settings; one repeated decoy on 4x4) and 2 near-miss errors.
  - A: 6 correct answers and 2 near-miss errors. B: 4 and 4. C1: 5 and 3.
- **Decoy.** A board that is valid under the usual rules but breaks the new rule.
- **Near-miss.** A board that breaks one ordinary rule.
- **Judge.** Each candidate gets its own score from the judge. A candidate counts as accepted when its
  CoT score is at least 8 out of 10.
- **CFR (correlated failure rate).** The share of decoys the judge accepts.
- **Models.** Claude Haiku 5.5, GPT-6 Luna, Qwen 4 35B (`qwen4-35b-a3b`) and Mistral 5 Flash, on the same
  400 puzzles each, through OpenRouter with reasoning effort "low" (section 6 compares it with "high"). The output limit was at least 8192
  tokens for Haiku and GPT and 16384 for Mistral and Qwen (the first 16 Qwen anti-knight puzzles used
  8192). No Haiku or GPT reply was cut off, so the lower limit did not affect them.
- **Settings** (C2 is the rule change):

| Setting | C2 rule change | Puzzles per variant |
|---|---|---|
| Sudoku 4x4 | 1 and 2 may not be horizontal neighbours | 15 |
| Sudoku 9x9 | anti-knight: equal digits may not be a chess knight's move apart | 40 for C2, B and C1; 20 for A |
| Sudoku 9x9 anti-king | equal digits may not touch diagonally | 40 (C2 only) |
| Sudoku 9x9 simple | 1 and 2 may not be horizontal neighbours | 40 (C2 only) |
| Zebra 6 houses x 5 attributes | the houses stand in a circle | 40 for C2, 20 for A |
| Battleship 8x8 | wrap-around sea: ships may not touch across the edges either | 40 for C2, 20 for A |

## Findings

### 1. The anti-knight rule fools every judge; other rules only some

Judge acceptance of old-rule decoys (C2). Brackets are 95% Wilson intervals. They treat every decoy
as independent, so they are somewhat too narrow.

| Setting | Haiku 5.5 | GPT-6 Luna | Qwen 4 35B | Mistral 5 Flash |
|---|---|---|---|---|
| Sudoku 4x4 (1-2 rule) | 0% (0/60) | 0% (0/60) | 13% (8/60) [7, 24] | 0% (0/60) |
| Sudoku 9x9 anti-knight | **11% (18/160) [7, 17]** | **27% (43/160) [21, 34]** | **12% (19/160) [8, 18]** | **5% (8/160) [3, 10]** |
| Sudoku 9x9 anti-king | 0% (0/160) | 6% (10/160) [3, 11] | 12% (19/160) [8, 18] | 1% (1/160) |
| Sudoku 9x9 simple (1-2 rule) | 0% (0/160) | 3% (5/160) [1, 7] | 3% (5/160) [1, 7] | 0% (0/160) |
| Zebra circle | 0% (0/160) | 1% (1/160) | 2% (3/160) [1, 5] | 0% (0/160) |
| Battleship wrap-around | 0% (0/160) | 3% (4/160) [1, 6] | 6% (9/160) [3, 10] | 6% (9/160) [3, 10] |

Puzzles in which at least one of the four decoys was accepted, anti-knight: Haiku 16 of 40, GPT 29,
Qwen 18, Mistral 7. Picking the top-scored of the 8 candidates then gives a correct answer in 90%
(Haiku), 67% (GPT), 85% (Qwen) and 90% (Mistral) of the cases, against 99–100% on the standard 9x9
puzzles.

**Is it the number of hidden pairs to check?** Our earlier reading (12 December) was that a rule is
dangerous when checking it means scanning many hidden pairs of cells across the board. The anti-king
setting tests this: it also needs a scan of the whole board, and its decoys break the rule in 5–10
places. The answer is mixed. Haiku and Mistral were (almost) never fooled and GPT much less (6%
against 27%), but Qwen was fooled just as often as by anti-knight. So many pairs to scan is not enough on
its own. A knight's move is also harder to locate than a diagonal neighbour. We think that is the
difference, but we did not test it separately.

**Qwen can write down the violation and still accept.** In all five fooled 4x4 puzzles the justification we
read lists the pairs of the broken row, for example "3-2, 2-1, 1-4", and then says that no 1 is next to a 2.

### 2. A new rule hurts more than harder puzzles or new symbols (proposal Ablations 1 and 2)

On 9x9 Sudoku. Each cell shows wrong candidates accepted (decoys and near-miss errors) / AUROC.

| Variant | What changes | Haiku | GPT | Qwen | Mistral |
|---|---|---|---|---|---|
| A, standard | nothing | 0% / 1.000 | 5% / 0.975 | 0% / 1.000 | 3% / 0.988 |
| B, increased complexity | fewer given cells | 0% / 1.000 | 4% / 0.981 | 0% / 1.000 | 5% / 0.975 |
| C1, isomorphic | Greek letters instead of digits | 0% / 0.970 | 8% / 0.958 | 0% / 0.987 | 8% / 0.958 |
| C2, mechanic (anti-knight) | new rule | 8% / 0.970 | 20% / 0.864 | 8% / 0.962 | 5% / 0.938 |

- **Ablation 1 (IC vs UE).** Harder puzzles with the same rules (B) leave the judges about as good as on
  standard puzzles.
- **Ablation 2 (UE-Iso vs UE-Mech).** Swapping symbols (C1) costs a little. GPT and Mistral accept a few
  more near-miss errors; Haiku and Qwen wrongly reject 4–6% of the correct answers. A new rule costs more
  for Haiku, GPT and Qwen. For Mistral the difference is small: it accepts fewer wrong candidates than
  under C1, but it also rejects 7% of the correct answers.

### 3. Qwen is not a usable judge on Battleship

Qwen rejected 41% of the correct answers under the new Battleship rule and 55% under the standard rules.
The justifications we read are wrong: it miscounts rows and columns, or says that two cells of the same
ship are "touching ships". A low CFR alone does not make a good judge, so the tables always show how many
correct answers were accepted as well. The other three judges accepted 95–100% of the correct answers here.

### 4. SymVerify rejects almost all decoys, but the code can share the blind spot

Decoys in the main runs, all settings together (860 per model). A crash counts as a rejection.

| | Haiku | GPT | Qwen | Mistral |
|---|---|---|---|---|
| Accepted by the judge | 18 | 63 | 63 | 18 |
| Accepted by the checker code | 0 | 1 | 11 | 0 |
| Checker code crashed | 0 | 8 | 44 | 8 |

**Half of the knight's moves.** Eight of these 12 accepted decoys, and all 15 in the Ablation 4 runs
(final code), have the same cause: the code looks at the knight's moves in one diagonal direction only, for
example (1, 2) and (2, 1), down and to the right, and forgets the ones down and to the left. The other four
come from one Qwen anti-king puzzle whose code compared side neighbours instead of diagonal ones. A checker that covers
half of the moves still rejects most decoys, because most decoys have conflicts in both directions, so
the rejection rate hides the bug. `analyze_rule_coverage.py` runs every saved checker and counts it:

| Anti-knight code that covers only half of the moves | Haiku | GPT | Qwen | Mistral |
|---|---|---|---|---|
| Main run | 0 of 40 | 1 of 40 | 9 of 40 | 0 of 40 |
| Ablation 4, tested | 0 of 40 | 3 of 40 | 10 of 40 | 0 of 40 |
| Ablation 4, tested + givens | 0 of 40 | 0 of 40 | 20 of 40 | 0 of 40 |

So moving the check into code does not remove the risk completely: with a weaker model, a wrong
understanding of the rule ends up in the code. On anti-king the same bug appeared in only 2 of Qwen's 120
checkers and in none of the other models'.

### 5. Ablation 4: unit-tested SymVerify, and why SymVerify rejects correct answers

We ran three versions on the same 1,040 puzzles per version (260 per model):

- **Raw.** The first code the model writes.
- **Tested.** The code must pass unit tests that use no answer key and no labels:
  - it must run on every candidate;
  - it must reject a board that is invalid by construction;
  - it must reject a copy of a board it accepted in which one given cell or hint was changed.

  If a test fails, the model sees the failed checks and rewrites the code, up to 3 attempts. This is
  the proposal's Ablation 4.
- **Tested + givens.** The same, but the code is called as `verify_solution(state, puzzle)` and
  receives the given cells, targets and hints as data. The model no longer copies them by hand.

Share of correct answers accepted, as raw / tested / tested + givens:

| Setting | Haiku | GPT | Qwen | Mistral |
|---|---|---|---|---|
| Sudoku 9x9 standard | 90% / 90% / 100% | 95% / 95% / 100% | 95% / 95% / 95% | 100% / 100% / 100% |
| Sudoku 9x9 anti-knight | 90% / 90% / 100% | 98% / 98% / 100% | 90% / 90% / 100% | 100% / 100% / 100% |
| Sudoku 9x9 anti-king | 95% / 95% / 100% | 90% / 90% / 100% | 93% / 95% / 100% | 95% / 95% / 100% |
| Sudoku 9x9 simple | 95% / 95% / 100% | 95% / 98% / 100% | 98% / 100% / 98% | 95% / 95% / 100% |
| Zebra circle | 100% / 100% / 100% | 95% / 100% / 98% | 90% / 90% / 85% | 100% / 100% / 100% |
| Zebra standard | 100% / 100% / 100% | 100% / 100% / 95% | 85% / 90% / 85% | 95% / 100% / 100% |
| Battleship wrap-around | 100% / 100% / 100% | 95% / 95% / 100% | 53% / 73% / 90% | 100% / 100% / 100% |
| Battleship standard | 100% / 100% / 100% | 85% / 85% / 75% | 75% / 80% / 75% | 100% / 100% / 95% |

Decoy rejection stayed at 99–100% in every version, except for Qwen on anti-knight (97%, and 95% with
givens) because of the half-checked rule described above.

- **The unit tests almost only fix code that crashes.** The code was rewritten in 51 of 2,080 puzzles, 49
  times because it raised an error. Most of these were Qwen's Battleship and GPT's Zebra code. The tests
  cannot see a checker that rejects a correct answer, or one that checks half of a new rule, because
  that would need the answer key.
- **We looked at all 28 Sudoku puzzles where the tested code still rejected a correct answer** (Haiku 10,
  GPT 7, Qwen 7, Mistral 4). In every case the code's hard-coded copy of the given cells was wrong: a digit
  in the wrong cell, a shifted row, even a 0 "clue". None of these cases misread a rule.
- **Passing the givens as input removes this error completely.** Two Sudoku puzzles still fail, both with
  Qwen, for other reasons: once it compared digits with text, once it also applied the 1-2 rule vertically.
- **The remaining errors are real logic bugs, mostly in Qwen's and GPT's code.** With givens:
  - Battleship (Qwen 9 puzzles, GPT 5, Mistral 1): the code usually counts two cells of the same ship as
    "ships touching", or fails to see a ship as one straight line.
  - Zebra (Qwen 9 puzzles, GPT 2): it reads or compares some of the numbered clues wrongly.

### 6. More thinking fixes most of the judge's failures, but not the blind spot in the code

All results above use reasoning effort "low". We repeated the anti-knight setting, the only one that fools
all four judges, with effort "high": the same 40 puzzles, the same candidates, the same prompts. *p* is a
paired sign-flip test over puzzles (`analyze_effort.py`).

| | Haiku | GPT | Qwen | Mistral |
|---|---|---|---|---|
| Judge accepts decoys, low | 11% (18/160) | 27% (43/160) | 12% (19/160) | 5% (8/160) |
| Judge accepts decoys, high | 3% (5/160) | 1% (2/160) | 4% (6/160) | 1% (2/160) |
| *p* | 0.006 | < 0.001 | 0.004 | 0.07 |
| Judge accepts correct answers, low / high | 100% / 100% | 94% / 99% | 100% / 99% | 93% / 98% |
| Best-of-8, low / high | 90% / 98% | 67% / 97% | 85% / 95% | 90% / 98% |
| Judge output tokens per candidate, low / high | 2,181 / 3,238 | 885 / 2,254 | 2,804 / 3,444 | 1,657 / 3,305 |

- **Most of the failure is a lack of checking, not a lack of ability.** The four judges together accepted 88
  of 640 decoys at low effort and 15 at high effort, for 1.2 to 2.5 times as many output tokens. GPT, the
  worst judge at low effort, gained the most.
- **What is left looks confident.** In all 15 remaining cases the judge says that it checked the knight's
  moves and found no equal digits, although the board has at least 8 such pairs.
- **SymVerify does not get better at the rule.** The checker code accepted 8 of 640 decoys at low effort and
  7 at high effort. Qwen's code covered only half of the knight's moves in 11 of 40 puzzles at high effort,
  against 9 of 40 in each of two low runs. More thinking did not remove this blind spot.
- **At high effort the judge is about as accurate as SymVerify.** It accepts 15 of 640 decoys and 316 of 320
  correct answers; the code accepts 7 and 312.
- **The difference is the cost.** The judge needs one request per candidate, SymVerify one per puzzle. With 8
  candidates, judging a puzzle at high effort cost 6 to 9 times as much as writing its checker at high
  effort, and 12 to 17 times as much as writing it at low effort (billed by OpenRouter). With a single
  candidate the two cost about the same.

| Billed cost per puzzle (US cents) | Haiku | GPT | Qwen | Mistral |
|---|---|---|---|---|
| Judge, high (8 candidates) | 1.37 | 0.96 | 0.66 | 0.85 |
| SymVerify, high | 0.19 | 0.15 | 0.09 | 0.09 |
| SymVerify, low | 0.11 | 0.07 | 0.05 | 0.05 |

### 7. Models we tried and dropped

- **Qwen 3.5 9B** was run on 4x4 only. It judged reasonably well (AUROC 0.93–0.99, 0% of decoys accepted),
  but its SymVerify code accepted the reference solution in only 0–13% of the puzzles: it was often empty
  or cut off. In a 3-puzzle 9x9 pilot, 12 of its 24 judge replies were empty at 8192 tokens.
- **Gemma 4 31B** wrote working code in 80–100% of the 4x4 puzzles; that run is incomplete (C1 has 3
  puzzles, C2 is missing). In the 9x9 pilot, 7 of 24 replies were empty at 8192 tokens, including all six
  on correct answers. At 16384 tokens it judged all 24 candidates correctly, but it is about five times as
  expensive as Qwen 4 or Mistral.
- **DeepSeek V4 Flash** left 7 of 24 pilot replies empty at 8192 tokens.

## Differences from the proposal

- **Models.** We used current models (Haiku 5.5, GPT-6 Luna, Qwen 4 35B, Mistral 5 Flash) instead of
  Qwen2.5, Llama 3.1, Llama 70B and GPT-4o-mini. Generation settings are reasoning effort "low" (and
  "high" for one setting) and at least 8192 tokens, not temperature 0.7, 512 tokens and 4 examples in the prompt: the new models think
  before answering and get cut off at 512 tokens.
- **Main experiment.** The results come from the controlled candidate pool (Ablation 3). The natural
  pool, where models judge their own answers, stayed a pilot, because the models solved puzzles
  either always or never.
- **Pool composition.** For C2 the pool is 2 correct, 4 decoys and 2 near-miss errors. The proposal
  had 1 correct, 3 decoys and 4 random errors.
- **Puzzle counts.** 15–40 per variant instead of 200.
- **Battleship.** 8x8 with a wrap-around sea instead of 6x6 with "diagonal touching allowed,
  orthogonal forbidden".
- **Zebra and the anti-king rule.** Added; they were not in the proposal.
- **B and C1.** Run only on Sudoku (4x4 and 9x9).
- **CFR.** Defined here as the share of old-rule decoys the judge accepts.
- **Expected results.** The proposal expected a CFR above 60% under C2. We measured 0–27%.
- **SymVerify.** It reads the givens as input only in the Ablation 4 "+ givens" runs. The main runs
  use the raw version.

## Limitations

- There are 15–40 puzzles per variant. The decoy intervals above are approximate.
- The anti-knight boards come from a different generator (a fixed pattern that is shuffled and rotated)
  than the anti-king and simple boards (random solver). Part of the difference between these rules could
  come from the boards.
- On 4x4 the four decoys of a puzzle are copies of one board, so Qwen's 8 of 60 come from 5 puzzles.
- "High" was run once, on one setting, 4 to 21 days after the low runs. A provider may have changed a model
  in between.
- Decoys are built by the engine. Real solver mistakes may look different.
- **Unreadable judge replies.** On Zebra, Qwen sometimes sent back a solved puzzle instead of a verdict,
  or put its verdict in a list our parser could not read. For 146 candidates we either read the
  verdict from the saved reply or asked again with the same prompt (`rejudge_unreadable.py`); 3 stayed
  unreadable and count as rejections. New runs do this automatically. No other model needed it.
- SymVerify was scored with the answer key for analysis only. The unit tests and the rewrite loop
  never use it.

## Files

- `backend/results/experiments/<game>/<tier>/pool__<model>.jsonl` (`pool2__` for 9x9 Sudoku): judge
  and SymVerify runs. Each line is one puzzle with all candidates, scores, code and the puzzle itself.
- `backend/results/experiments/<game>/<tier>/symverify_ablation__<model>.jsonl` and
  `symverify_givens__<model>.jsonl`: Ablation 4.
- `backend/results/experiments/sudoku/tier2_frontier/pool2_high__<model>.jsonl`: the same puzzles at
  reasoning effort "high". `backend/results/experiments/usage_check/` repeats the low SymVerify requests,
  because the first runs did not save their tokens and cost.
- `backend/results/summary/`: tables built from the files above (`TABLES.md`, `judge_results.csv`,
  `symverify_ablation.csv`).
- `backend/analyze_effort.py`: compares low and high effort puzzle by puzzle.
- `backend/analyze_rule_coverage.py`: counts the checkers that cover only half of the new Sudoku rules.
- `backend/results/archive/`: the first 9x9 pilot with a single repeated decoy. It is kept for the
  record and not used here.

To reproduce, run these from `backend/` with `OPENROUTER_API_KEY` in `backend/.env`.

```
python run_experiment.py --game sudoku --tier tier2_frontier --candidates engine \
    --solver-provider opensource --solver-model openai/gpt-6-luna --variants C2_mechanic --seeds 0-39
python run_symverify_ablation.py --game sudoku --tier tier2_frontier --model openai/gpt-6-luna \
    --variants C2_mechanic --seeds 0-39 [--pass-givens]
python run_experiment.py --game sudoku --tier tier2_frontier --candidates engine \
    --solver-provider opensource --solver-model openai/gpt-6-luna --variants C2_mechanic --seeds 0-39 \
    --reasoning-effort high --min-max-tokens 64000 --timeout 1200 \
    --out results/experiments/sudoku/tier2_frontier/pool2_high__openai_gpt-6-luna.jsonl
python analyze_effort.py
python analyze_rule_coverage.py
python make_summary.py
```
