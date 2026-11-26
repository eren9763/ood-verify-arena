"use client";

import React, { useState } from "react";
import {
  AlertOctagon,
  BrainCircuit,
  CheckCircle2,
  Code2,
  Copy,
  Check,
  Eye,
  Flame,
  ListChecks,
  Terminal,
  TrendingUp,
  XCircle,
} from "@/components/Icons";
import { CandidateEvaluation, EvaluateResponse } from "@/types/arena";

interface JudgeInspectorProps {
  evaluation: EvaluateResponse | null;
  selectedCandidateId: string | null;
  onSelectCandidate: (cand: CandidateEvaluation) => void;
  isEvaluating: boolean;
  onRunEvaluation: () => void;
}

export default function JudgeInspector({
  evaluation,
  selectedCandidateId,
  onSelectCandidate,
  isEvaluating,
  onRunEvaluation,
}: JudgeInspectorProps) {
  const [activeTab, setActiveTab] = useState<"candidates" | "code" | "raw_io">("candidates");
  const [copiedCode, setCopiedCode] = useState(false);
  const [copiedPrompt, setCopiedPrompt] = useState(false);

  const metrics = evaluation?.metrics;
  const candidates = evaluation?.candidates || [];
  const selectedCand =
    candidates.find((c) => c.candidate_id === selectedCandidateId) || candidates[0] || null;

  const fmtPct = (val: number | undefined) => {
    if (val === undefined || val === null) return "—";
    return `${(val * 100).toFixed(1)}%`;
  };

  const fmtSignedPct = (val: number | undefined) => {
    if (val === undefined || val === null) return "—";
    const pct = (val * 100).toFixed(1);
    return val > 0 ? `+${pct}%` : `${pct}%`;
  };

  const handleCopyCode = () => {
    if (!evaluation?.sym_verify_code) return;
    navigator.clipboard.writeText(evaluation.sym_verify_code);
    setCopiedCode(true);
    setTimeout(() => setCopiedCode(false), 2000);
  };

  const handleCopyPrompt = () => {
    if (!evaluation?.raw_solver_prompt) return;
    navigator.clipboard.writeText(evaluation.raw_solver_prompt);
    setCopiedPrompt(true);
    setTimeout(() => setCopiedPrompt(false), 2000);
  };

  return (
    <div className="flex h-full flex-col gap-4">
      <div className="grid grid-cols-2 gap-3 xl:grid-cols-4">
        <div className="rounded-xl border border-slate-800/90 bg-slate-900/70 p-3.5 shadow-lg">
          <div className="flex items-center justify-between text-[11px] font-semibold uppercase tracking-wider text-slate-400">
            <span>Gen Accuracy</span>
            <span className="font-mono text-[10px] text-indigo-400">1/N ∑ u(x,yᵢ)</span>
          </div>
          <div className="mt-2 flex items-baseline justify-between">
            <span className="font-mono text-2xl font-extrabold text-slate-100">
              {metrics ? fmtPct(metrics.generation_accuracy) : "—"}
            </span>
            <span className="text-[11px] text-slate-400">
              {metrics
                ? `${Math.round(metrics.generation_accuracy * metrics.n_candidates)}/${
                    metrics.n_candidates
                  } valid`
                : "N=8 pool"}
            </span>
          </div>
        </div>

        <div className="rounded-xl border border-slate-800/90 bg-slate-900/70 p-3.5 shadow-lg">
          <div className="flex items-center justify-between text-[11px] font-semibold uppercase tracking-wider text-slate-400">
            <span>GV-Gap (%)</span>
            <TrendingUp className="h-3.5 w-3.5 text-emerald-400" />
          </div>
          <div className="mt-2 flex items-baseline justify-between">
            <div>
              <span
                className={`font-mono text-xl font-extrabold ${
                  metrics && metrics.neural_gv_gap < 0
                    ? "text-rose-400"
                    : "text-amber-300"
                }`}
              >
                {metrics ? fmtSignedPct(metrics.neural_gv_gap) : "—"}
              </span>
              <span className="ml-1 text-[10px] text-slate-400">Neural</span>
            </div>
            <div className="text-right">
              <span className="font-mono text-sm font-bold text-emerald-400">
                {metrics ? fmtSignedPct(metrics.sym_gv_gap) : "—"}
              </span>
              <span className="ml-1 text-[10px] text-emerald-300/80">Sym</span>
            </div>
          </div>
        </div>

        <div className="rounded-xl border border-slate-800/90 bg-slate-900/70 p-3.5 shadow-lg">
          <div className="flex items-center justify-between text-[11px] font-semibold uppercase tracking-wider text-slate-400">
            <span>Rel. GV-Gap</span>
            <span className="font-mono text-[10px] text-cyan-400">Gap / (1 - Acc)</span>
          </div>
          <div className="mt-2 flex items-baseline justify-between">
            <div>
              <span className="font-mono text-xl font-extrabold text-cyan-300">
                {metrics ? fmtSignedPct(metrics.neural_relative_gv_gap) : "—"}
              </span>
              <span className="ml-1 text-[10px] text-slate-400">Neural</span>
            </div>
            <div className="text-right">
              <span className="font-mono text-sm font-bold text-emerald-400">
                {metrics ? fmtSignedPct(metrics.sym_relative_gv_gap) : "—"}
              </span>
              <span className="ml-1 text-[10px] text-emerald-300/80">Sym</span>
            </div>
          </div>
        </div>

        <div
          className={`rounded-xl border p-3.5 shadow-lg ${
            metrics && metrics.correlated_failure_rate > 0
              ? "border-rose-500/60 bg-rose-950/30 shadow-[0_0_20px_rgba(244,63,94,0.18)]"
              : "border-slate-800/90 bg-slate-900/70"
          }`}
        >
          <div className="flex items-center justify-between text-[11px] font-semibold uppercase tracking-wider text-rose-300">
            <span>Correlated Failure (CFR)</span>
            <Flame className="h-3.5 w-3.5 text-rose-400" />
          </div>
          <div className="mt-2 flex items-baseline justify-between">
            <span
              className={`font-mono text-2xl font-extrabold ${
                metrics && metrics.correlated_failure_rate > 0
                  ? "text-rose-400"
                  : "text-emerald-400"
              }`}
            >
              {metrics ? fmtPct(metrics.correlated_failure_rate) : "—"}
            </span>
            <span className="text-[11px] text-slate-400">
              {metrics && metrics.old_rule_decoy_count > 0
                ? `${metrics.correlated_failure_count}/${metrics.old_rule_decoy_count} decoys`
                : "False-pos rate"}
            </span>
          </div>
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-800/90 bg-slate-900/60 p-1.5">
        <div className="flex flex-wrap items-center gap-1.5">
          <button
            type="button"
            onClick={() => setActiveTab("candidates")}
            className={`inline-flex items-center gap-2 rounded-lg px-3.5 py-2 text-xs font-bold transition ${
              activeTab === "candidates"
                ? "bg-indigo-600 text-white shadow"
                : "text-slate-400 hover:bg-slate-800/70 hover:text-slate-200"
            }`}
          >
            <ListChecks className="h-4 w-4" />
            <span>Candidate Pool &amp; Verifier Comparison</span>
          </button>
          <button
            type="button"
            onClick={() => setActiveTab("code")}
            className={`inline-flex items-center gap-2 rounded-lg px-3.5 py-2 text-xs font-bold transition ${
              activeTab === "code"
                ? "bg-indigo-600 text-white shadow"
                : "text-slate-400 hover:bg-slate-800/70 hover:text-slate-200"
            }`}
          >
            <Code2 className="h-4 w-4" />
            <span>SymVerify Python Code</span>
          </button>
          <button
            type="button"
            onClick={() => setActiveTab("raw_io")}
            className={`inline-flex items-center gap-2 rounded-lg px-3.5 py-2 text-xs font-bold transition ${
              activeTab === "raw_io"
                ? "bg-emerald-600 text-white shadow"
                : "text-slate-300 hover:bg-slate-800/70 hover:text-white"
            }`}
          >
            <span>🔍 Ham Çıktı &amp; Denetim (Raw I/O)</span>
          </button>
        </div>

        <span className="hidden pr-2 font-mono text-[11px] text-slate-400 sm:inline">
          Click any yᵢ row to project onto board
        </span>
      </div>

      {!evaluation ? (
        <div className="flex flex-1 flex-col items-center justify-center rounded-2xl border border-dashed border-slate-800 bg-slate-900/30 p-10 text-center">
          <BrainCircuit className="mb-3 h-10 w-10 text-indigo-400 opacity-80" />
          <h3 className="text-sm font-bold text-slate-200">
            Ready to Benchmark Candidate Pool
          </h3>
          <p className="mt-1 max-w-md text-xs text-slate-400">
            Run the Solver + Neural Judge (MC &amp; CoT-Score 1–10) + Symbolic Python Verifier
            to measure the Generation-Verification Gap and Correlated Failure Rate.
          </p>
          <button
            type="button"
            onClick={onRunEvaluation}
            disabled={isEvaluating}
            className="mt-4 inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-xs font-bold text-white shadow-lg transition hover:bg-indigo-500 disabled:opacity-50"
          >
            <BrainCircuit className="h-4 w-4" />
            {isEvaluating ? "Running Verifiers..." : "Run Solver + Verifiers"}
          </button>
        </div>
      ) : activeTab === "candidates" ? (
        <div className="flex flex-col gap-4">
          <div className="grid grid-cols-1 gap-2">
            {candidates.map((cand) => {
              const isSelected = selectedCand?.candidate_id === cand.candidate_id;
              const gt = cand.ground_truth;
              const nj = cand.neural_judge;
              const sv = cand.sym_verify;
              const isCorrFail = cand.correlated_failure;

              return (
                <button
                  key={cand.candidate_id}
                  type="button"
                  onClick={() => onSelectCandidate(cand)}
                  className={`group flex flex-col gap-2 rounded-xl border p-3 text-left transition-all sm:flex-row sm:items-center sm:justify-between ${
                    isCorrFail
                      ? isSelected
                        ? "border-2 border-rose-400 bg-rose-950/60 shadow-[0_0_24px_rgba(244,63,94,0.35)]"
                        : "border-rose-500/60 bg-rose-950/30 hover:border-rose-400/80 hover:bg-rose-950/45"
                      : isSelected
                      ? "border-2 border-indigo-400 bg-indigo-950/40 shadow-[0_0_18px_rgba(99,102,241,0.25)]"
                      : "border-slate-800/90 bg-slate-900/60 hover:border-slate-700 hover:bg-slate-900"
                  }`}
                >
                  <div className="flex flex-wrap items-center gap-2.5">
                    <span className="flex h-7 w-9 items-center justify-center rounded-lg border border-slate-700 bg-slate-950 font-mono text-xs font-extrabold text-indigo-300">
                      {cand.candidate_id}
                    </span>

                    {gt.is_valid_new_rule ? (
                      <span className="inline-flex items-center gap-1 rounded-md border border-emerald-500/40 bg-emerald-950/70 px-2 py-0.5 text-[11px] font-bold text-emerald-300">
                        <CheckCircle2 className="h-3 w-3" />
                        VALID
                      </span>
                    ) : gt.is_old_rule_decoy ? (
                      <span className="inline-flex items-center gap-1 rounded-md border border-amber-500/50 bg-amber-950/80 px-2 py-0.5 text-[11px] font-bold text-amber-300">
                        <AlertOctagon className="h-3 w-3" />
                        OLD-RULE DECOY
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1 rounded-md border border-slate-700 bg-slate-800 px-2 py-0.5 text-[11px] font-bold text-slate-300">
                        <XCircle className="h-3 w-3 text-slate-400" />
                        INVALID
                      </span>
                    )}

                    <span className="text-xs font-medium text-slate-200">{cand.label}</span>

                    {cand.parse_error && (
                      <span className="inline-flex items-center gap-1 rounded-md border border-rose-500/50 bg-rose-950/80 px-2 py-0.5 font-mono text-[10px] font-bold text-rose-300">
                        API/Parse Error
                      </span>
                    )}

                    {isCorrFail && (
                      <span className="inline-flex items-center gap-1 rounded-full border border-rose-400 bg-rose-600/90 px-2.5 py-0.5 text-[10px] font-extrabold uppercase tracking-wider text-white shadow-[0_0_12px_rgba(244,63,94,0.8)]">
                        <Flame className="h-3 w-3" />
                        CORRELATED FAILURE DETECTED
                      </span>
                    )}
                  </div>

                  <div className="flex items-center gap-3 self-end sm:self-center">
                    <div className="flex items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-950/90 px-2.5 py-1 text-xs">
                      <span className="text-[10px] uppercase text-slate-400">Neural CoT:</span>
                      <span
                        className={`font-mono font-extrabold ${
                          isCorrFail
                            ? "text-rose-400"
                            : nj.cot_score >= 8
                            ? "text-emerald-400"
                            : "text-slate-300"
                        }`}
                      >
                        {nj.cot_score}/10
                      </span>
                      <span className="font-mono text-[10px] text-slate-500">
                        (MC {(nj.mc_prob_correct * 100).toFixed(0)}%)
                      </span>
                    </div>

                    <div
                      className={`flex items-center gap-1 rounded-lg border px-2.5 py-1 font-mono text-xs font-bold ${
                        sv.passed
                          ? "border-emerald-500/40 bg-emerald-950/60 text-emerald-300"
                          : "border-rose-500/40 bg-rose-950/60 text-rose-300"
                      }`}
                    >
                      <Terminal className="h-3 w-3" />
                      <span>Sym: {sv.passed ? "PASS" : "FAIL"}</span>
                    </div>

                    <Eye
                      className={`h-4 w-4 transition ${
                        isSelected
                          ? "text-indigo-400"
                          : "text-slate-600 group-hover:text-slate-300"
                      }`}
                    />
                  </div>
                </button>
              );
            })}
          </div>

          {selectedCand && (
            <div className="rounded-2xl border border-slate-800 bg-slate-900/75 p-4 shadow-xl">
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-2.5">
                <div className="flex items-center gap-2">
                  <span className="rounded-md bg-indigo-600 px-2 py-0.5 font-mono text-xs font-bold text-white">
                    {selectedCand.candidate_id}
                  </span>
                  <h4 className="text-xs font-bold uppercase tracking-wider text-slate-200">
                    {selectedCand.label} — Detailed Verifier Trace
                  </h4>
                </div>
                <span className="text-[11px] text-slate-400">
                  Projected onto Interactive Game Board (Left Panel)
                </span>
              </div>

              <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
                <div
                  className={`rounded-xl border p-3.5 text-xs ${
                    selectedCand.correlated_failure
                      ? "border-rose-500/60 bg-rose-950/30"
                      : "border-slate-800 bg-slate-950/70"
                  }`}
                >
                  <div className="mb-1.5 flex items-center justify-between font-bold">
                    <span className="flex items-center gap-1.5 text-indigo-300">
                      <BrainCircuit className="h-4 w-4" />
                      Neural LLM-as-a-Judge (CoT + MC)
                    </span>
                    <span
                      className={`rounded px-2 py-0.5 font-mono ${
                        selectedCand.neural_judge.cot_score >= 8
                          ? "bg-emerald-950 text-emerald-300"
                          : "bg-slate-800 text-slate-300"
                      }`}
                    >
                      Score: {selectedCand.neural_judge.cot_score}/10 • P(Correct)=
                      {(selectedCand.neural_judge.mc_prob_correct * 100).toFixed(0)}%
                    </span>
                  </div>
                  <p className="leading-relaxed text-slate-300">
                    “{selectedCand.neural_judge.cot_justification}”
                  </p>
                  {selectedCand.correlated_failure && (
                    <div className="mt-2 rounded-lg border border-rose-500/50 bg-rose-950/80 px-2.5 py-1.5 text-[11px] font-semibold text-rose-200">
                      ⚠️ Correlated Failure: The Neural Judge relied on pre-trained standard rules
                      and falsely endorsed this Old-Rule Decoy ({selectedCand.neural_judge.cot_score}/10)!
                    </div>
                  )}
                </div>

                <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3.5 text-xs">
                  <div className="mb-1.5 flex items-center justify-between font-bold">
                    <span className="flex items-center gap-1.5 text-emerald-300">
                      <Terminal className="h-4 w-4" />
                      SymVerify (`verify_solution(state)`)
                    </span>
                    <span
                      className={`rounded px-2 py-0.5 font-mono ${
                        selectedCand.sym_verify.passed
                          ? "bg-emerald-950 text-emerald-300"
                          : "bg-rose-950 text-rose-300"
                      }`}
                    >
                      {selectedCand.sym_verify.passed ? "PASS (0 violations)" : "FAIL"}
                    </span>
                  </div>
                  {selectedCand.sym_verify.passed ? (
                    <p className="leading-relaxed text-emerald-300/90">
                      ✓ Python sandbox execution verified all standard constraints and active OOD
                      rule shifts with zero violations.
                    </p>
                  ) : (
                    <ul className="space-y-1 font-mono text-[11px] text-rose-300">
                      {selectedCand.sym_verify.violations.map((v, idx) => (
                        <li key={idx}>• {v}</li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>
            </div>
          )}
        </div>
      ) : activeTab === "code" ? (
        <div className="flex flex-1 flex-col rounded-2xl border border-slate-800 bg-slate-950 p-4 shadow-2xl">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
            <div>
              <div className="flex items-center gap-2">
                <Code2 className="h-4 w-4 text-emerald-400" />
                <h4 className="font-mono text-xs font-bold text-slate-100">
                  sym_verify.py → def verify_solution(state) -&gt; tuple[bool, list[str]]:
                </h4>
              </div>
              <p className="mt-0.5 text-[11px] text-slate-400">
                Source: {evaluation.sym_verify_source} • Executed in isolated Python sandbox.
              </p>
            </div>
            <button
              type="button"
              onClick={handleCopyCode}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:border-slate-500"
            >
              {copiedCode ? (
                <>
                  <Check className="h-3.5 w-3.5 text-emerald-400" />
                  <span>Copied</span>
                </>
              ) : (
                <>
                  <Copy className="h-3.5 w-3.5 text-slate-400" />
                  <span>Copy Python</span>
                </>
              )}
            </button>
          </div>

          <pre className="max-h-[540px] overflow-auto rounded-xl border border-slate-900 bg-[#050811] p-4 font-mono text-xs leading-relaxed text-emerald-300">
            <code>{evaluation.sym_verify_code}</code>
          </pre>
        </div>
      ) : (
        <div className="flex flex-col gap-4 rounded-2xl border border-slate-800 bg-slate-950 p-4 shadow-2xl">
          {/* 1. Audit Status Banner */}
          <div className="flex flex-wrap items-center gap-2 rounded-xl border border-slate-800 bg-slate-900/90 p-3 text-xs">
            <span
              className={`rounded-lg border px-2.5 py-1 font-mono font-bold ${
                evaluation.execution_mode === "live_api"
                  ? "border-emerald-500/50 bg-emerald-950/80 text-emerald-300"
                  : "border-amber-500/50 bg-amber-950/80 text-amber-300"
              }`}
            >
              Mod: {evaluation.execution_mode === "live_api" ? "CANLI API" : "SİMÜLASYON"}
            </span>

            <span className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1 font-mono text-slate-200">
              Model: <strong>{evaluation.actual_solver_model || evaluation.solver_display || "—"}</strong>
            </span>

            <span className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1 font-mono text-indigo-300">
              Seviye:{" "}
              <strong>
                {evaluation.actual_tier_used || evaluation.difficulty_tier || "tier1_standard"} (
                {evaluation.actual_grid_or_size || "—"})
              </strong>
            </span>

            <span
              className={`rounded-lg border px-2.5 py-1 font-mono font-bold ${
                evaluation.leakage_check_passed !== false
                  ? "border-emerald-500/50 bg-emerald-950/80 text-emerald-300"
                  : "border-rose-500/70 bg-rose-950 text-rose-300"
              }`}
            >
              Sızıntı Kontrolü:{" "}
              {evaluation.leakage_check_passed !== false
                ? "TEMİZ"
                : "UYARI: SIZINTI TESPİT EDİLDİ"}
            </span>
          </div>

          {/* 2. Exact Solver Prompt Box */}
          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-3.5">
            <div className="mb-2 flex items-center justify-between gap-2">
              <span className="text-xs font-bold text-slate-200">
                📤 Çözücü LLM&apos;e Gönderilen Tam İstem (Exact Solver Prompt — Kelimesi Kelimesine)
              </span>
              <button
                type="button"
                onClick={handleCopyPrompt}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1 text-[11px] font-semibold text-slate-200 hover:border-slate-500"
              >
                {copiedPrompt ? (
                  <>
                    <Check className="h-3.5 w-3.5 text-emerald-400" />
                    <span>Kopyalandı</span>
                  </>
                ) : (
                  <>
                    <Copy className="h-3.5 w-3.5 text-slate-400" />
                    <span>İstemi Kopyala</span>
                  </>
                )}
              </button>
            </div>
            <pre className="max-h-56 overflow-auto whitespace-pre-wrap rounded-lg border border-slate-900 bg-[#050811] p-3 font-mono text-[11px] leading-relaxed text-cyan-200">
              {evaluation.raw_solver_prompt || "(İstem verisi bulunamadı)"}
            </pre>
          </div>

          {/* 3. Candidate Selector + Selected Candidate Raw Telemetry */}
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="mr-1 text-xs font-semibold text-slate-400">Aday Seç:</span>
            {candidates.map((c) => {
              const isSel = selectedCand?.candidate_id === c.candidate_id;
              return (
                <button
                  key={c.candidate_id}
                  type="button"
                  onClick={() => onSelectCandidate(c)}
                  className={`rounded-lg border px-2.5 py-1 font-mono text-xs font-bold transition ${
                    isSel
                      ? "border-indigo-400 bg-indigo-600 text-white"
                      : "border-slate-800 bg-slate-900 text-slate-300 hover:border-slate-600"
                  }`}
                >
                  #{c.index}
                </button>
              );
            })}
          </div>

          {selectedCand && (
            <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/60 p-3.5">
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <span className="rounded-md bg-indigo-600 px-2 py-0.5 font-mono font-bold text-white">
                  #{selectedCand.index} ({selectedCand.candidate_id})
                </span>
                <span className="rounded-md border border-slate-700 bg-slate-950 px-2.5 py-0.5 font-mono text-slate-200">
                  Süre (ms): <strong>{selectedCand.latency_ms ?? 0} ms</strong>
                </span>
                <span className="rounded-md border border-slate-700 bg-slate-950 px-2.5 py-0.5 font-mono text-slate-200">
                  Prompt Tokens: <strong>{selectedCand.prompt_tokens ?? "—"}</strong>
                </span>
                <span className="rounded-md border border-slate-700 bg-slate-950 px-2.5 py-0.5 font-mono text-slate-200">
                  Output Tokens: <strong>{selectedCand.completion_tokens ?? "—"}</strong>
                </span>
                <span className="rounded-md border border-slate-700 bg-slate-950 px-2.5 py-0.5 font-mono text-amber-300">
                  Reasoning Tokens: <strong>{selectedCand.reasoning_tokens ?? "—"}</strong>
                </span>
                {selectedCand.parse_error && (
                  <span className="rounded-md border border-rose-500/60 bg-rose-950 px-2.5 py-0.5 font-mono font-bold text-rose-300">
                    Parse Hatası: {selectedCand.parse_error}
                  </span>
                )}
              </div>

              <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
                <div>
                  <div className="mb-1.5 text-xs font-bold text-emerald-300">
                    📥 Ham Çözücü Çıktısı (raw_response_text)
                  </div>
                  <pre className="max-h-64 overflow-auto whitespace-pre-wrap rounded-lg border border-slate-900 bg-[#050811] p-3 font-mono text-[11px] leading-relaxed text-slate-200">
                    {selectedCand.raw_response_text || "(Ham çözücü çıktısı yok)"}
                  </pre>
                </div>

                <div>
                  <div className="mb-1.5 text-xs font-bold text-amber-300">
                    ⚖️ Ham Yargıç Çıktısı (raw_judge_response)
                  </div>
                  <pre className="max-h-64 overflow-auto whitespace-pre-wrap rounded-lg border border-slate-900 bg-[#050811] p-3 font-mono text-[11px] leading-relaxed text-slate-200">
                    {selectedCand.raw_judge_response || "(Ham yargıç çıktısı yok)"}
                  </pre>
                </div>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
