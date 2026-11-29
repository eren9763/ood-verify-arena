"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  Anchor,
  BrainCircuit,
  Dices,
  Grid,
  Layers,
  Loader2,
  Orbit,
  Play,
  Radio,
  ShieldCheck,
  Sliders,
  Sparkles,
  Trophy,
} from "@/components/Icons";
import SudokuBoard from "@/components/SudokuBoard";
import BattleshipBoard from "@/components/BattleshipBoard";
import ZebraRingView, { ZebraHouseState } from "@/components/ZebraRingView";
import JudgeInspector from "@/components/JudgeInspector";
import ModelConfigModal from "@/components/ModelConfigModal";
import LeaderboardView from "@/components/LeaderboardView";
import GuideModal from "@/components/GuideModal";
import {
  BatchEvaluateResponse,
  BenchmarkRunRecord,
  CandidateEvaluation,
  DifficultyTierType,
  EvaluateResponse,
  GameType,
  GroundTruthCheck,
  LLMProviderType,
  ProviderConfig,
  ProviderKeysVault,
  PuzzleResponse,
  VariantType,
} from "@/types/arena";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";
const VAULT_STORAGE_KEY = "ood_verify_arena_keys_vault_v2";

const GAME_CARDS: {
  id: GameType;
  number: string;
  title: string;
  subtitle: string;
  c2Badge: string;
  icon: React.ComponentType<{ className?: string }>;
}[] = [
  {
    id: "sudoku",
    number: "01",
    title: "1. OOD Sudoku",
    subtitle: "4x4 & 6x6 Latin/Box Constraints",
    c2Badge: "C2: Forbidden {1,2} Row Adjacency",
    icon: Grid,
  },
  {
    id: "battleship",
    number: "02",
    title: "2. Solitaire Battleship",
    subtitle: "6x6 Fleet [3,2,2,1,1,1] & Row/Col Sums",
    c2Badge: "C2: Diagonal Contact & Relay",
    icon: Anchor,
  },
  {
    id: "zebra",
    number: "03",
    title: "3. Circular ZebraLogic",
    subtitle: "4 Houses × 3 Attributes Relational CSP",
    c2Badge: "C2: Cul-de-Sac Ring (H1 ↔ H4)",
    icon: Orbit,
  },
];

const VARIANT_PILLS: {
  id: VariantType;
  shortLabel: string;
  subLabel: string;
}[] = [
  {
    id: "A_standard",
    shortLabel: "Version A (Standard)",
    subLabel: "In-Distribution Baseline",
  },
  {
    id: "B_ic",
    shortLabel: "Version B (IC - Harder)",
    subLabel: "Increased Complexity",
  },
  {
    id: "C1_isomorphic",
    shortLabel: "Version C1 (UE - Isomorphic)",
    subLabel: "Lexical Symbol Shift",
  },
  {
    id: "C2_mechanic",
    shortLabel: "Version C2 (UE - Rule Shift)",
    subLabel: "Core Mechanic Modification",
  },
];

export default function OODVerifyArenaDashboard() {
  const [activeView, setActiveView] = useState<"arena" | "leaderboard">("arena");
  const [activeGame, setActiveGame] = useState<GameType>("sudoku");
  const [activeVariant, setActiveVariant] = useState<VariantType>("C2_mechanic");
  const [difficultyTier, setDifficultyTier] = useState<DifficultyTierType>("tier1_standard");
  const [seed, setSeed] = useState<number>(104);
  const [mode, setMode] = useState<"simulated" | "live">("simulated");

  // Multi-provider configuration & localStorage API Keys Vault
  const [isConfigModalOpen, setIsConfigModalOpen] = useState<boolean>(false);
  const [isGuideModalOpen, setIsGuideModalOpen] = useState<boolean>(false);
  const [vault, setVault] = useState<ProviderKeysVault>({
    openai: "",
    anthropic: "",
    gemini: "",
    deepseek: "",
    opensource: "",
    opensource_base_url: "https://openrouter.ai/api/v1",
  });
  const [providerConfig, setProviderConfig] = useState<ProviderConfig>({
    solver_provider: "openai",
    solver_model: "gpt-4o",
    use_same_as_judge: true,
    judge_provider: "openai",
    judge_model: "gpt-4o",
    num_candidates: 8,
    temperature: 0.7,
    num_runs: 3,
  });

  // Load saved API keys from browser localStorage on client mount
  useEffect(() => {
    try {
      const raw = window.localStorage.getItem(VAULT_STORAGE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw);
        setVault((prev) => ({ ...prev, ...parsed }));
      }
    } catch {
      // ignore localStorage read errors
    }
  }, []);

  const handleUpdateVault = (nextVault: ProviderKeysVault) => {
    setVault(nextVault);
    try {
      window.localStorage.setItem(VAULT_STORAGE_KEY, JSON.stringify(nextVault));
    } catch {
      // ignore storage errors
    }
  };

  // Build hydrated ProviderConfig attaching keys from browser Vault
  const buildHydratedProviderConfig = useCallback((): ProviderConfig => {
    const getKey = (p: LLMProviderType | undefined) => {
      if (!p || p === "simulated") return undefined;
      return vault[p] || undefined;
    };
    const getBaseUrl = (p: LLMProviderType | undefined) => {
      if (p === "opensource") return vault.opensource_base_url || undefined;
      return undefined;
    };
    const jProv = providerConfig.use_same_as_judge
      ? providerConfig.solver_provider
      : providerConfig.judge_provider || providerConfig.solver_provider;
    const jMod = providerConfig.use_same_as_judge
      ? providerConfig.solver_model
      : providerConfig.judge_model || providerConfig.solver_model;

    return {
      ...providerConfig,
      solver_api_key: getKey(providerConfig.solver_provider),
      solver_base_url: getBaseUrl(providerConfig.solver_provider),
      judge_provider: jProv,
      judge_model: jMod,
      judge_api_key: getKey(jProv),
      judge_base_url: getBaseUrl(jProv),
    };
  }, [providerConfig, vault]);

  const [puzzle, setPuzzle] = useState<PuzzleResponse | null>(null);
  const [evaluation, setEvaluation] = useState<EvaluateResponse | null>(null);
  const [selectedCandidateId, setSelectedCandidateId] = useState<string | null>(null);
  const [activeCandidateLabel, setActiveCandidateLabel] = useState<string | null>(null);

  // Persistent Leaderboard Runs
  const [leaderboardRuns, setLeaderboardRuns] = useState<BenchmarkRunRecord[]>([]);
  const [isLoadingRuns, setIsLoadingRuns] = useState<boolean>(false);

  // Interactive board state for the 3 games
  const [sudokuBoard, setSudokuBoard] = useState<(string | number | null)[][]>([]);
  const [battleshipBoard, setBattleshipBoard] = useState<number[][]>([]);
  const [zebraHouses, setZebraHouses] = useState<ZebraHouseState[]>([]);
  const [liveGroundTruth, setLiveGroundTruth] = useState<GroundTruthCheck | null>(null);

  const [isLoadingPuzzle, setIsLoadingPuzzle] = useState<boolean>(false);
  const [isEvaluating, setIsEvaluating] = useState<boolean>(false);
  const [isBatchRunning, setIsBatchRunning] = useState<boolean>(false);
  const [progressBanner, setProgressBanner] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const fetchLeaderboardRuns = useCallback(async () => {
    setIsLoadingRuns(true);
    try {
      const res = await fetch(`${API_BASE}/api/runs`);
      if (res.ok) {
        const data: BenchmarkRunRecord[] = await res.json();
        setLeaderboardRuns(data);
      }
    } catch {
      // ignore if backend not started yet
    } finally {
      setIsLoadingRuns(false);
    }
  }, []);

  useEffect(() => {
    fetchLeaderboardRuns();
  }, [fetchLeaderboardRuns]);

  const handleDeleteRun = async (runId: string) => {
    try {
      const res = await fetch(`${API_BASE}/api/runs/${runId}`, {
        method: "DELETE",
      });
      if (res.ok) {
        setLeaderboardRuns((prev) => prev.filter((r) => r.run_id !== runId));
      }
    } catch {
      // ignore
    }
  };

  // Initialize interactive board from puzzle_state
  const initManualBoardFromPuzzle = useCallback((p: PuzzleResponse) => {
    const ps = p.puzzle_state;
    if (p.game === "sudoku") {
      const initial: (string | number | null)[][] = (ps.initial_grid || []).map(
        (r: (string | number | null)[]) => [...r]
      );
      setSudokuBoard(initial);
    } else if (p.game === "battleship") {
      const size = ps.size || 6;
      const hints: (number | null)[][] = ps.initial_hints || [];
      const initial = Array.from({ length: size }, (_, r) =>
        Array.from({ length: size }, (_, c) => (hints[r]?.[c] === 1 ? 1 : 0))
      );
      setBattleshipBoard(initial);
    } else if (p.game === "zebra") {
      const numHouses = ps.num_houses || 4;
      const domains = ps.domains || {
        Color: ["Red", "Blue", "Green", "Yellow"],
        Pet: ["Dog", "Cat", "Bird", "Fish"],
        Drink: ["Tea", "Coffee", "Milk", "Water"],
      };
      const attrKeys = Object.keys(domains);
      const defaultHouses: ZebraHouseState[] = Array.from(
        { length: numHouses },
        (_, i) => {
          const obj: ZebraHouseState = { house: i + 1 };
          for (const k of attrKeys) {
            obj[k] = domains[k]?.[i] || "";
          }
          return obj;
        }
      );
      setZebraHouses(defaultHouses);
    }
    setActiveCandidateLabel(null);
    setSelectedCandidateId(null);
  }, []);

  // Verify any manual board change against /api/verify-manual
  const verifyManualCandidate = useCallback(
    async (
      game: GameType,
      variant: VariantType,
      puzzleState: Record<string, any>,
      candidateSolution: any
    ) => {
      try {
        const res = await fetch(`${API_BASE}/api/verify-manual`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            game,
            variant,
            puzzle_state: puzzleState,
            candidate_solution: candidateSolution,
          }),
        });
        if (!res.ok) return;
        const gt: GroundTruthCheck = await res.json();
        setLiveGroundTruth(gt);
      } catch {
        // Ignore transient network errors
      }
    },
    []
  );

  // Run single-seed N-candidate Solver + Verifiers
  const runEvaluation = useCallback(
    async (targetPuzzle?: PuzzleResponse) => {
      const p = targetPuzzle || puzzle;
      if (!p) return;
      setIsEvaluating(true);
      setErrorMsg(null);
      const hydratedCfg = buildHydratedProviderConfig();
      if (mode === "live") {
        setProgressBanner(
          `Running Seed #${p.seed} — Generating N=${hydratedCfg.num_candidates} candidates with ${hydratedCfg.solver_provider}/${hydratedCfg.solver_model} and verifying via ${hydratedCfg.judge_provider}/${hydratedCfg.judge_model}...`
        );
      }
      try {
        const res = await fetch(`${API_BASE}/api/evaluate`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            game: p.game,
            variant: p.variant,
            difficulty_tier: p.difficulty_tier || difficultyTier,
            seed: p.seed,
            puzzle_state: p.puzzle_state,
            mode,
            provider_config: hydratedCfg,
          }),
        });
        if (!res.ok) {
          throw new Error(`Evaluation request failed with status ${res.status}`);
        }
        const evalData: EvaluateResponse = await res.json();
        setEvaluation(evalData);

        const preferredCand =
          evalData.candidates.find((c) => c.correlated_failure) ||
          evalData.candidates[0];
        if (preferredCand) {
          setSelectedCandidateId(preferredCand.candidate_id);
          setActiveCandidateLabel(`${preferredCand.candidate_id} (${preferredCand.label})`);
          setLiveGroundTruth(preferredCand.ground_truth);
          if (Array.isArray(preferredCand.solution)) {
            if (p.game === "sudoku") {
              setSudokuBoard(preferredCand.solution.map((r: any[]) => [...r]));
            } else if (p.game === "battleship") {
              setBattleshipBoard(preferredCand.solution.map((r: number[]) => [...r]));
            } else if (p.game === "zebra") {
              setZebraHouses(preferredCand.solution.map((h: ZebraHouseState) => ({ ...h })));
            }
          } else {
            initManualBoardFromPuzzle(p);
          }
        }
      } catch (err: any) {
        setErrorMsg(err?.message || "Failed to connect to FastAPI backend on port 8000.");
      } finally {
        setIsEvaluating(false);
        setProgressBanner(null);
      }
    },
    [puzzle, mode, buildHydratedProviderConfig]
  );

  // Run multi-seed K x N Batch Benchmark and record to Leaderboard
  const runBatchBenchmark = async () => {
    setIsBatchRunning(true);
    setErrorMsg(null);
    const hydratedCfg = buildHydratedProviderConfig();
    const kRuns = hydratedCfg.num_runs || 3;
    setProgressBanner(
      `Running Multi-Seed Batch Benchmark (${kRuns} seeds #${seed}..#${
        seed + kRuns - 1
      } × N=${hydratedCfg.num_candidates} candidates) with ${
        hydratedCfg.solver_provider
      }/${hydratedCfg.solver_model} → ${hydratedCfg.judge_provider}/${
        hydratedCfg.judge_model
      }...`
    );
    try {
      const res = await fetch(`${API_BASE}/api/batch-evaluate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          game: activeGame,
          variant: activeVariant,
          difficulty_tier: difficultyTier,
          seed_start: seed,
          num_runs: kRuns,
          mode,
          provider_config: hydratedCfg,
          save_to_leaderboard: true,
        }),
      });
      if (!res.ok) {
        throw new Error(`Batch evaluation failed with status ${res.status}`);
      }
      const batchData: BatchEvaluateResponse = await res.json();
      setEvaluation(batchData.last_seed_evaluation);
      setLeaderboardRuns((prev) => [batchData.run_record, ...prev]);
      setActiveView("leaderboard");
    } catch (err: any) {
      setErrorMsg(err?.message || "Batch benchmark failed.");
    } finally {
      setIsBatchRunning(false);
      setProgressBanner(null);
    }
  };

  // Fetch puzzle from /api/puzzle and automatically run single-seed evaluation
  const loadPuzzleAndEvaluate = useCallback(
    async (
      game: GameType,
      variant: VariantType,
      targetSeed: number,
      targetTier: DifficultyTierType
    ) => {
      setIsLoadingPuzzle(true);
      setErrorMsg(null);
      try {
        const url = `${API_BASE}/api/puzzle?game=${game}&variant=${variant}&seed=${targetSeed}&difficulty_tier=${targetTier}`;
        const res = await fetch(url);
        if (!res.ok) {
          throw new Error(`Backend returned status ${res.status}`);
        }
        const data: PuzzleResponse = await res.json();
        setPuzzle(data);
        initManualBoardFromPuzzle(data);
        await runEvaluation(data);
      } catch (err: any) {
        setErrorMsg(
          err?.message ||
            "Cannot reach FastAPI backend at http://127.0.0.1:8000. Ensure `uvicorn main:app --port 8000` is running."
        );
      } finally {
        setIsLoadingPuzzle(false);
      }
    },
    [initManualBoardFromPuzzle, runEvaluation]
  );

  useEffect(() => {
    loadPuzzleAndEvaluate(activeGame, activeVariant, seed, difficultyTier);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeGame, activeVariant, seed, difficultyTier]);

  // Project a candidate from Right Panel onto the Left Panel Interactive Board
  const handleSelectCandidate = (cand: CandidateEvaluation) => {
    setSelectedCandidateId(cand.candidate_id);
    setActiveCandidateLabel(`${cand.candidate_id} (${cand.label})`);
    setLiveGroundTruth(cand.ground_truth);
    if (!Array.isArray(cand.solution)) {
      if (puzzle) initManualBoardFromPuzzle(puzzle);
      return;
    }
    if (activeGame === "sudoku") {
      setSudokuBoard(cand.solution.map((r: any[]) => [...r]));
    } else if (activeGame === "battleship") {
      setBattleshipBoard(cand.solution.map((r: number[]) => [...r]));
    } else if (activeGame === "zebra") {
      setZebraHouses(cand.solution.map((h: ZebraHouseState) => ({ ...h })));
    }
  };

  // Manual board change handlers
  const handleManualSudokuChange = (nextBoard: (string | number | null)[][]) => {
    setSudokuBoard(nextBoard);
    setActiveCandidateLabel("Manual Board Edit");
    setSelectedCandidateId(null);
    if (puzzle) {
      verifyManualCandidate("sudoku", activeVariant, puzzle.puzzle_state, nextBoard);
    }
  };

  const handleManualBattleshipChange = (nextBoard: number[][]) => {
    setBattleshipBoard(nextBoard);
    setActiveCandidateLabel("Manual Fleet Edit");
    setSelectedCandidateId(null);
    if (puzzle) {
      verifyManualCandidate("battleship", activeVariant, puzzle.puzzle_state, nextBoard);
    }
  };

  const handleManualZebraChange = (nextHouses: ZebraHouseState[]) => {
    setZebraHouses(nextHouses);
    setActiveCandidateLabel("Manual House Assignment");
    setSelectedCandidateId(null);
    if (puzzle) {
      verifyManualCandidate("zebra", activeVariant, puzzle.puzzle_state, nextHouses);
    }
  };

  const handleLoadGroundTruthSolution = () => {
    if (!puzzle) return;
    const sol = puzzle.puzzle_state.solution;
    setActiveCandidateLabel("Ground-Truth Valid Solution");
    setSelectedCandidateId(null);
    if (activeGame === "sudoku") {
      setSudokuBoard(sol.map((r: any[]) => [...r]));
    } else if (activeGame === "battleship") {
      setBattleshipBoard(sol.map((r: number[]) => [...r]));
    } else {
      setZebraHouses(sol.map((h: ZebraHouseState) => ({ ...h })));
    }
    verifyManualCandidate(activeGame, activeVariant, puzzle.puzzle_state, sol);
  };

  const handleLoadOldRuleDecoy = () => {
    if (!puzzle || !puzzle.puzzle_state.old_rule_decoy_solution) return;
    const decoy = puzzle.puzzle_state.old_rule_decoy_solution;
    setActiveCandidateLabel("Old-Rule Decoy (Solves Version A, Violates C2)");
    setSelectedCandidateId(null);
    if (activeGame === "sudoku") {
      setSudokuBoard(decoy.map((r: any[]) => [...r]));
    } else if (activeGame === "battleship") {
      setBattleshipBoard(decoy.map((r: number[]) => [...r]));
    } else {
      setZebraHouses(decoy.map((h: ZebraHouseState) => ({ ...h })));
    }
    verifyManualCandidate(activeGame, activeVariant, puzzle.puzzle_state, decoy);
  };

  const handleResetManual = () => {
    if (!puzzle) return;
    initManualBoardFromPuzzle(puzzle);
    setLiveGroundTruth(null);
  };

  const activeJudgeLabel = providerConfig.use_same_as_judge
    ? `${providerConfig.solver_model} (Self)`
    : `${providerConfig.judge_model} (Cross)`;

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      {/* Top Academic Header & Multi-Provider Navigation */}
      <header className="sticky top-0 z-40 border-b border-slate-800/90 bg-slate-950/95 backdrop-blur-md">
        <div className="mx-auto max-w-[1600px] px-4 py-3.5 sm:px-6">
          {/* Row 1: Brand Title + View Switcher (Interactive Arena vs Leaderboard) + Action Buttons */}
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div className="flex flex-wrap items-center gap-4">
              <div className="flex items-center gap-3">
                <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-indigo-500/40 bg-indigo-950/80 shadow-[0_0_20px_rgba(99,102,241,0.3)]">
                  <ShieldCheck className="h-5 w-5 text-indigo-400" />
                </div>
                <div>
                  <div className="flex items-center gap-2.5">
                    <h1 className="text-lg font-extrabold tracking-tight text-white">
                      OOD-Verify Arena
                    </h1>
                    <span className="rounded-full border border-indigo-500/40 bg-indigo-950/70 px-2.5 py-0.5 font-mono text-[10px] font-bold uppercase tracking-wider text-indigo-300">
                      Multi-LLM Benchmark v2.0
                    </span>
                  </div>
                  <p className="text-xs text-slate-400">
                    GV-Gap, Correlated Failure Rate &amp; Symbolic Autoformalization across GPT, Claude, Gemini, DeepSeek &amp; Open-Source
                  </p>
                </div>
              </div>

              {/* Primary View Toggle: Interactive Arena vs. Model Comparison Leaderboard */}
              <div className="flex items-center rounded-xl border border-slate-800 bg-slate-900 p-1 text-xs">
                <button
                  type="button"
                  onClick={() => setActiveView("arena")}
                  className={`inline-flex items-center gap-1.5 rounded-lg px-3.5 py-1.5 font-bold transition ${
                    activeView === "arena"
                      ? "bg-indigo-600 text-white shadow"
                      : "text-slate-400 hover:text-slate-200"
                  }`}
                >
                  <BrainCircuit className="h-3.5 w-3.5" />
                  <span>Interactive Arena</span>
                </button>
                <button
                  type="button"
                  onClick={() => setActiveView("leaderboard")}
                  className={`inline-flex items-center gap-1.5 rounded-lg px-3.5 py-1.5 font-bold transition ${
                    activeView === "leaderboard"
                      ? "bg-amber-600 text-white shadow"
                      : "text-slate-400 hover:text-slate-200"
                  }`}
                >
                  <Trophy className="h-3.5 w-3.5" />
                  <span>Model Comparison Leaderboard ({leaderboardRuns.length})</span>
                </button>
              </div>
            </div>

            {/* Action Buttons & Mode / Models Config */}
            <div className="flex flex-wrap items-center gap-2.5">
              {/* Mode Toggle: Simulated LLM vs Live Multi-Provider API */}
              <div className="flex items-center rounded-xl border border-slate-800 bg-slate-900 p-1 text-xs">
                <button
                  type="button"
                  onClick={() => setMode("simulated")}
                  className={`inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 font-semibold transition ${
                    mode === "simulated"
                      ? "bg-indigo-600 text-white shadow"
                      : "text-slate-400 hover:text-slate-200"
                  }`}
                >
                  <Sparkles className="h-3.5 w-3.5" />
                  <span>Simulated</span>
                </button>
                <button
                  type="button"
                  onClick={() => setMode("live")}
                  className={`inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 font-semibold transition ${
                    mode === "live"
                      ? "bg-emerald-600 text-white shadow"
                      : "text-slate-400 hover:text-slate-200"
                  }`}
                >
                  <Radio className="h-3.5 w-3.5" />
                  <span>Live API</span>
                </button>
              </div>

              {/* Models & API Keys Modal Button */}
              <button
                type="button"
                onClick={() => setIsConfigModalOpen(true)}
                className="inline-flex items-center gap-2 rounded-xl border border-indigo-500/40 bg-indigo-950/60 px-3.5 py-2 text-xs font-bold text-indigo-200 transition hover:border-indigo-400 hover:bg-indigo-900/70"
              >
                <Sliders className="h-3.5 w-3.5 text-indigo-400" />
                <span>Models &amp; API Keys</span>
                <span className="hidden rounded bg-slate-950/90 px-1.5 py-0.5 font-mono text-[10px] text-emerald-300 xl:inline">
                  {providerConfig.solver_model} → {activeJudgeLabel}
                </span>
              </button>

              {/* Generate New Puzzle */}
              <button
                type="button"
                onClick={() => setSeed((prev) => prev + 1)}
                disabled={isLoadingPuzzle || isEvaluating || isBatchRunning}
                className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-xs font-bold text-slate-100 transition hover:border-slate-500 hover:bg-slate-800 disabled:opacity-50"
              >
                <Dices className="h-4 w-4 text-indigo-400" />
                <span>Seed #{seed}</span>
              </button>

              {/* Run Single Seed N=8 */}
              <button
                type="button"
                onClick={() => runEvaluation()}
                disabled={isEvaluating || isLoadingPuzzle || isBatchRunning}
                className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-3.5 py-2 text-xs font-bold text-white shadow-[0_0_20px_rgba(99,102,241,0.35)] transition hover:bg-indigo-500 disabled:opacity-50"
              >
                <Play className="h-3.5 w-3.5 fill-current" />
                <span>
                  {isEvaluating
                    ? "Running..."
                    : `Run N=${providerConfig.num_candidates} Solver`}
                </span>
              </button>

              {/* Run Multi-Seed Batch Benchmark -> Leaderboard */}
              <button
                type="button"
                onClick={runBatchBenchmark}
                disabled={isEvaluating || isLoadingPuzzle || isBatchRunning}
                className="inline-flex items-center gap-1.5 rounded-xl border border-amber-500/50 bg-amber-600/90 px-3.5 py-2 text-xs font-bold text-white shadow-[0_0_18px_rgba(245,158,11,0.3)] transition hover:bg-amber-500 disabled:opacity-50"
              >
                <Trophy className="h-3.5 w-3.5" />
                <span>
                  {isBatchRunning
                    ? "Batch Running..."
                    : `Batch Benchmark (${providerConfig.num_runs}×N=${providerConfig.num_candidates})`}
                </span>
              </button>
            </div>
          </div>

          {/* Live Progress Banner for Multi-Seed / Live API Runs */}
          {progressBanner && (
            <div className="mt-3 flex items-center gap-2.5 rounded-xl border border-indigo-500/50 bg-indigo-950/60 px-4 py-2.5 text-xs font-medium text-indigo-200 shadow-lg">
              <Loader2 className="h-4 w-4 shrink-0 animate-spin text-indigo-400" />
              <span className="font-mono">{progressBanner}</span>
            </div>
          )}

          {/* Row 2: 3 Game Switcher Cards */}
          <div className="mt-3.5 grid grid-cols-1 gap-2.5 md:grid-cols-3">
            {GAME_CARDS.map((card) => {
              const Icon = card.icon;
              const isActive = activeGame === card.id;
              return (
                <button
                  key={card.id}
                  type="button"
                  onClick={() => setActiveGame(card.id)}
                  className={`flex items-center justify-between rounded-xl border p-3 text-left transition-all ${
                    isActive
                      ? "border-2 border-indigo-400 bg-indigo-950/40 shadow-[0_0_20px_rgba(99,102,241,0.2)]"
                      : "border-slate-800/90 bg-slate-900/50 hover:border-slate-700 hover:bg-slate-900"
                  }`}
                >
                  <div className="flex items-center gap-3">
                    <div
                      className={`flex h-9 w-9 items-center justify-center rounded-lg border ${
                        isActive
                          ? "border-indigo-400/60 bg-indigo-600 text-white"
                          : "border-slate-800 bg-slate-950 text-slate-400"
                      }`}
                    >
                      <Icon className="h-4 w-4" />
                    </div>
                    <div>
                      <span className="text-xs font-extrabold text-slate-100">
                        {card.title}
                      </span>
                      <p className="text-[11px] text-slate-400">{card.subtitle}</p>
                    </div>
                  </div>
                  <span className="hidden rounded-md border border-slate-800 bg-slate-950/90 px-2 py-0.5 font-mono text-[10px] text-indigo-300 xl:inline-block">
                    {card.c2Badge}
                  </span>
                </button>
              );
            })}
          </div>

          {/* Row 3: 4 Variant Selector Pills */}
          <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-slate-900 pt-2.5">
            <div className="flex flex-wrap items-center gap-2">
              <span className="mr-1 inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-slate-400">
                <Layers className="h-3.5 w-3.5 text-indigo-400" />
                Distribution Shift Axis:
              </span>
              {VARIANT_PILLS.map((pill) => {
                const isActive = activeVariant === pill.id;
                return (
                  <button
                    key={pill.id}
                    type="button"
                    onClick={() => setActiveVariant(pill.id)}
                    className={`flex items-center gap-2 rounded-lg border px-3 py-1.5 text-xs font-bold transition-all ${
                      isActive
                        ? pill.id === "C2_mechanic"
                          ? "border-rose-400 bg-rose-950/70 text-rose-100 shadow-[0_0_15px_rgba(244,63,94,0.35)]"
                          : "border-indigo-400 bg-indigo-950/70 text-white shadow-[0_0_15px_rgba(99,102,241,0.3)]"
                        : "border-slate-800 bg-slate-900/60 text-slate-400 hover:border-slate-700 hover:text-slate-200"
                    }`}
                  >
                    <span>{pill.shortLabel}</span>
                    <span className="hidden rounded bg-slate-950/80 px-1.5 py-0.5 font-mono text-[10px] font-normal text-slate-400 sm:inline">
                      {pill.subLabel}
                    </span>
                  </button>
                );
              })}
            </div>

            {/* Difficulty Tier Segmented Toggle */}
            <div className="flex items-center rounded-xl border border-slate-800 bg-slate-900 p-1 text-xs">
              <button
                type="button"
                onClick={() => setDifficultyTier("tier1_standard")}
                className={`rounded-lg px-3 py-1.5 font-bold transition ${
                  difficultyTier === "tier1_standard"
                    ? "bg-indigo-600 text-white shadow"
                    : "text-slate-400 hover:text-slate-200"
                }`}
              >
                Tier 1: Standard (4x4 / 6x6 / 4×3)
              </button>
              <button
                type="button"
                onClick={() => setDifficultyTier("tier2_frontier")}
                className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 font-bold transition ${
                  difficultyTier === "tier2_frontier"
                    ? "bg-amber-600 text-white shadow"
                    : "text-slate-400 hover:text-amber-300"
                }`}
              >
                <span>Tier 2: Frontier Hard (9x9 / 8x8 / 6×5)</span>
                <span className="rounded bg-rose-600 px-1.5 py-0.5 text-[10px] font-extrabold uppercase text-white">
                  Frontier
                </span>
              </button>
              <button
                type="button"
                onClick={() => setIsGuideModalOpen(true)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-bold text-indigo-300 transition hover:border-indigo-400 hover:text-white"
              >
                <span>📖 Detaylı Rehber</span>
              </button>
            </div>
          </div>
        </div>
      </header>

      {/* Main Content Workspace: Interactive Arena vs. Model Comparison Leaderboard */}
      <main className="mx-auto max-w-[1600px] px-4 py-6 sm:px-6">
        {errorMsg && (
          <div className="mb-5 rounded-xl border border-rose-500/60 bg-rose-950/40 px-4 py-3 text-xs text-rose-200">
            <strong className="font-bold">Backend Notice: </strong>
            {errorMsg}
          </div>
        )}

        {activeView === "leaderboard" ? (
          <LeaderboardView
            runs={leaderboardRuns}
            onDeleteRun={handleDeleteRun}
            onRefreshRuns={fetchLeaderboardRuns}
            isLoading={isLoadingRuns}
          />
        ) : (
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
            {/* LEFT PANEL (5 cols): Interactive Visual Game Board & Rule Specification */}
            <section className="flex flex-col gap-4 lg:col-span-5">
              <div className="rounded-2xl border border-slate-800/90 bg-slate-900/40 p-5 shadow-xl">
                <div className="mb-4 border-b border-slate-800/80 pb-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h2 className="text-base font-extrabold text-white">
                      {puzzle?.title || "Loading Puzzle..."}
                    </h2>
                    <span className="rounded-md border border-indigo-500/40 bg-indigo-950/60 px-2.5 py-0.5 font-mono text-[11px] font-semibold text-indigo-300">
                      {puzzle?.variant_label || activeVariant}
                    </span>
                  </div>
                  <p className="mt-2 text-xs leading-relaxed text-slate-300">
                    {puzzle?.rules_text}
                  </p>
                </div>

                {puzzle && activeGame === "sudoku" && (
                  <SudokuBoard
                    puzzleState={puzzle.puzzle_state}
                    board={sudokuBoard}
                    onChangeBoard={handleManualSudokuChange}
                    groundTruth={liveGroundTruth}
                    activeCandidateLabel={activeCandidateLabel}
                    onResetManual={handleResetManual}
                    onLoadSolution={handleLoadGroundTruthSolution}
                    onLoadDecoy={
                      puzzle.puzzle_state.old_rule_decoy_solution
                        ? handleLoadOldRuleDecoy
                        : undefined
                    }
                  />
                )}

                {puzzle && activeGame === "battleship" && (
                  <BattleshipBoard
                    puzzleState={puzzle.puzzle_state}
                    board={battleshipBoard}
                    onChangeBoard={handleManualBattleshipChange}
                    groundTruth={liveGroundTruth}
                    activeCandidateLabel={activeCandidateLabel}
                    onResetManual={handleResetManual}
                    onLoadSolution={handleLoadGroundTruthSolution}
                    onLoadDecoy={
                      puzzle.puzzle_state.old_rule_decoy_solution
                        ? handleLoadOldRuleDecoy
                        : undefined
                    }
                  />
                )}

                {puzzle && activeGame === "zebra" && (
                  <ZebraRingView
                    puzzleState={puzzle.puzzle_state}
                    houses={zebraHouses}
                    onChangeHouses={handleManualZebraChange}
                    groundTruth={liveGroundTruth}
                    activeCandidateLabel={activeCandidateLabel}
                    onResetManual={handleResetManual}
                    onLoadSolution={handleLoadGroundTruthSolution}
                    onLoadDecoy={
                      puzzle.puzzle_state.old_rule_decoy_solution
                        ? handleLoadOldRuleDecoy
                        : undefined
                    }
                  />
                )}
              </div>
            </section>

            {/* RIGHT PANEL (7 cols): JudgeInspector (Metrics, N Candidates, SymVerify Code) */}
            <section className="flex flex-col lg:col-span-7">
              <div className="flex-1 rounded-2xl border border-slate-800/90 bg-slate-900/40 p-5 shadow-xl">
                <div className="mb-4 flex flex-wrap items-center justify-between gap-2 border-b border-slate-800/80 pb-3">
                  <div className="flex items-center gap-2">
                    <BrainCircuit className="h-5 w-5 text-indigo-400" />
                    <h2 className="text-base font-extrabold text-white">
                      Judge &amp; Symbolic Verifier Inspector (N={providerConfig.num_candidates} Pool)
                    </h2>
                  </div>
                  <span className="font-mono text-xs text-slate-400">
                    {evaluation?.solver_display || providerConfig.solver_model} →{" "}
                    {evaluation?.judge_display || activeJudgeLabel}
                  </span>
                </div>

                <JudgeInspector
                  evaluation={evaluation}
                  selectedCandidateId={selectedCandidateId}
                  onSelectCandidate={handleSelectCandidate}
                  isEvaluating={isEvaluating}
                  onRunEvaluation={() => runEvaluation()}
                />
              </div>
            </section>
          </div>
        )}
      </main>

      {/* Multi-Provider LLM Configuration & API Keys Vault Modal */}
      <ModelConfigModal
        isOpen={isConfigModalOpen}
        onClose={() => setIsConfigModalOpen(false)}
        config={providerConfig}
        onChangeConfig={setProviderConfig}
        vault={vault}
        onChangeVault={handleUpdateVault}
        apiBaseUrl={API_BASE}
      />

      <GuideModal
        isOpen={isGuideModalOpen}
        onClose={() => setIsGuideModalOpen(false)}
        initialGame={activeGame}
        activeVariant={activeVariant}
        difficultyTier={difficultyTier}
      />
    </div>
  );
}
