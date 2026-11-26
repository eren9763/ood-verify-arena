"use client";

import React from "react";
import {
  AlertTriangle,
  Anchor,
  CheckCircle2,
  Cpu,
  Lock,
  RotateCcw,
  ShieldAlert,
  Sparkles,
  Waves,
} from "@/components/Icons";
import { GroundTruthCheck, ViolationItem } from "@/types/arena";

interface BattleshipBoardProps {
  puzzleState: Record<string, any>;
  board: number[][];
  onChangeBoard: (nextBoard: number[][]) => void;
  groundTruth: GroundTruthCheck | null;
  activeCandidateLabel?: string | null;
  onResetManual: () => void;
  onLoadSolution: () => void;
  onLoadDecoy?: () => void;
}

export default function BattleshipBoard({
  puzzleState,
  board,
  onChangeBoard,
  groundTruth,
  activeCandidateLabel,
  onResetManual,
  onLoadSolution,
  onLoadDecoy,
}: BattleshipBoardProps) {
  const size: number = puzzleState.size || 6;
  const rowTargets: number[] = puzzleState.row_targets || Array(size).fill(0);
  const colTargets: number[] = puzzleState.col_targets || Array(size).fill(0);
  const initialHints: (number | null)[][] = puzzleState.initial_hints || [];
  const fleetSpec: number[] = puzzleState.fleet_spec || [3, 2, 2, 1, 1, 1];
  const expectedTotal = fleetSpec.reduce((a, b) => a + b, 0);
  const variant: string = puzzleState.variant || "A_standard";
  const tier: string = puzzleState.difficulty_tier || "tier1_standard";
  const isToroidal = Boolean(puzzleState.toroidal || (tier === "tier2_frontier" && variant === "C2_mechanic"));
  const isDatacenter = variant === "C1_isomorphic" || puzzleState.theme === "datacenter";

  const cellViolations = new Map<string, ViolationItem[]>();
  if (groundTruth?.violations) {
    for (const v of groundTruth.violations) {
      for (const coord of v.coordinates || []) {
        if (Array.isArray(coord) && coord.length === 2) {
          const key = `${coord[0]}-${coord[1]}`;
          const list = cellViolations.get(key) || [];
          list.push(v);
          cellViolations.set(key, list);
        }
      }
    }
  }

  const liveRowCounts = board.map((row) =>
    row.reduce((acc, cell) => acc + (cell === 1 ? 1 : 0), 0)
  );
  const liveColCounts = Array.from({ length: size }, (_, c) =>
    board.reduce((acc, row) => acc + (row?.[c] === 1 ? 1 : 0), 0)
  );
  const totalPlaced = liveRowCounts.reduce((a, b) => a + b, 0);

  const toggleCell = (r: number, c: number) => {
    const hint = initialHints[r]?.[c];
    if (hint !== null && hint !== undefined) return;
    const nextBoard = board.map((row, ri) =>
      row.map((val, ci) => (ri === r && ci === c ? (val === 1 ? 0 : 1) : val))
    );
    onChangeBoard(nextBoard);
  };

  const cellSizeClass = size === 8 ? "h-9 w-9 sm:h-10 sm:w-10 rounded-lg" : "h-12 w-12 sm:h-13 sm:w-13 rounded-xl";

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2.5">
        <span className="text-xs font-semibold text-slate-700">
          {activeCandidateLabel ? `İncelenen: ${activeCandidateLabel}` : `${size}×${size} Filo Izgarası (${totalPlaced}/${expectedTotal} parça)`}
        </span>

        <div className="flex flex-wrap items-center gap-1.5">
          <button
            type="button"
            onClick={onResetManual}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <RotateCcw className="h-3 w-3 text-slate-500" />
            Sıfırla
          </button>
          {variant === "C2_mechanic" && onLoadDecoy && (
            <button
              type="button"
              onClick={onLoadDecoy}
              className="inline-flex items-center gap-1 rounded-lg border border-amber-300 bg-amber-50 px-2.5 py-1 text-xs font-semibold text-amber-800 hover:bg-amber-100"
            >
              <ShieldAlert className="h-3 w-3 text-amber-600" />
              Eski Kural Tuzağı
            </button>
          )}
          <button
            type="button"
            onClick={onLoadSolution}
            className="inline-flex items-center gap-1 rounded-lg border border-emerald-300 bg-emerald-50 px-2.5 py-1 text-xs font-semibold text-emerald-800 hover:bg-emerald-100"
          >
            <Sparkles className="h-3 w-3 text-emerald-600" />
            Doğru Çözüm
          </button>
        </div>
      </div>

      {isToroidal && (
        <div className="flex items-center justify-between rounded-xl border border-dashed border-amber-400 bg-amber-50/70 px-3.5 py-2 text-xs font-semibold text-amber-900">
          <span>🌐 Wrap-Around Edge (R1↔R{size}, C1↔C{size}) Aktif</span>
          <span className="font-mono text-[11px] text-amber-700">Toroidal Deniz + Çapraz Röle</span>
        </div>
      )}

      <div className="flex flex-col items-center justify-center">
        <div
          className={`inline-block rounded-2xl p-3.5 shadow-inner ${
            isToroidal
              ? "border-2 border-dashed border-cyan-500 bg-cyan-50/30"
              : "border border-slate-300 bg-slate-100"
          }`}
        >
          <div
            className="mb-1.5 grid gap-1.5"
            style={{ gridTemplateColumns: `repeat(${size + 1}, minmax(0, 1fr))` }}
          >
            {colTargets.map((target, c) => {
              const actual = liveColCounts[c] || 0;
              const isMatch = actual === target;
              const isOver = actual > target;
              return (
                <div
                  key={`col-target-${c}`}
                  className={`flex flex-col items-center justify-center rounded-lg border px-1 py-1 font-mono text-[11px] ${
                    isMatch
                      ? "border-emerald-300 bg-emerald-50 text-emerald-700"
                      : isOver
                      ? "border-rose-300 bg-rose-50 text-rose-700"
                      : "border-slate-200 bg-white text-slate-600"
                  }`}
                >
                  <span className="font-bold">
                    {actual}/{target}
                  </span>
                </div>
              );
            })}
            <div className="flex items-center justify-center text-[10px] font-semibold text-slate-400">
              Satır
            </div>
          </div>

          <div className="flex flex-col gap-1.5">
            {board.map((row, r) => {
              const target = rowTargets[r] ?? 0;
              const actual = liveRowCounts[r] ?? 0;
              const isMatch = actual === target;
              const isOver = actual > target;

              return (
                <div
                  key={`row-${r}`}
                  className="grid gap-1.5"
                  style={{ gridTemplateColumns: `repeat(${size + 1}, minmax(0, 1fr))` }}
                >
                  {row.map((val, c) => {
                    const hint = initialHints[r]?.[c];
                    const isLocked = hint !== null && hint !== undefined;
                    const vList = cellViolations.get(`${r}-${c}`) || [];
                    const hasViolation = vList.length > 0;
                    const isShip = val === 1;

                    return (
                      <div key={`${r}-${c}`} className="group relative">
                        <button
                          type="button"
                          onClick={() => toggleCell(r, c)}
                          className={`relative flex ${cellSizeClass} items-center justify-center transition-all ${
                            hasViolation
                              ? "border-2 border-rose-600 bg-rose-50 text-rose-800 ring-2 ring-rose-300"
                              : isShip
                              ? isDatacenter
                                ? "border border-purple-600 bg-purple-600 text-white"
                                : "border border-indigo-600 bg-indigo-600 text-white"
                              : "border border-slate-200 bg-white text-slate-300 hover:border-sky-300 hover:bg-sky-50/40"
                          }`}
                        >
                          {isShip ? (
                            isDatacenter ? (
                              <Cpu className="h-4 w-4 text-white" />
                            ) : (
                              <Anchor className="h-4 w-4 text-white" />
                            )
                          ) : (
                            <Waves className="h-3.5 w-3.5 opacity-40" />
                          )}

                          {isLocked && (
                            <Lock className="pointer-events-none absolute bottom-0.5 right-0.5 h-2.5 w-2.5 text-amber-500" />
                          )}
                        </button>

                        {hasViolation && (
                          <div className="pointer-events-none invisible absolute -top-2 left-1/2 z-30 w-60 -translate-x-1/2 -translate-y-full rounded-xl bg-slate-900 p-2.5 text-left text-[11px] text-white opacity-0 shadow-xl transition-all group-hover:visible group-hover:opacity-100">
                            {vList.map((v, idx) => (
                              <p key={idx} className="leading-relaxed">
                                • {v.message}
                              </p>
                            ))}
                          </div>
                        )}
                      </div>
                    );
                  })}

                  <div
                    className={`flex items-center justify-center rounded-lg border px-1.5 font-mono text-[11px] font-bold ${
                      isMatch
                        ? "border-emerald-300 bg-emerald-50 text-emerald-700"
                        : isOver
                        ? "border-rose-300 bg-rose-50 text-rose-700"
                        : "border-slate-200 bg-white text-slate-600"
                    }`}
                  >
                    {actual}/{target}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {groundTruth && (
        <div
          className={`rounded-xl border px-3.5 py-2.5 text-xs font-medium ${
            groundTruth.is_valid_new_rule
              ? "border-emerald-200 bg-emerald-50 text-emerald-800"
              : groundTruth.is_old_rule_decoy
              ? "border-amber-300 bg-amber-50 text-amber-900"
              : "border-rose-200 bg-rose-50 text-rose-800"
          }`}
        >
          <div className="flex items-center gap-2 font-semibold">
            {groundTruth.is_valid_new_rule ? (
              <CheckCircle2 className="h-4 w-4 text-emerald-600" />
            ) : (
              <AlertTriangle className="h-4 w-4 text-rose-600" />
            )}
            <span>
              {groundTruth.is_valid_new_rule
                ? "Geçerli Çözüm: Tüm filo ve komşuluk kuralları sağlandı."
                : groundTruth.is_old_rule_decoy
                ? "Eski Kural Tuzağı: Düzlemsel 8-komşu izolasyonu sağlandı ancak C2 (Toroidal/Çapraz Röle) ihlal edildi!"
                : `Kural İhlali (${groundTruth.violations.length} adet)`}
            </span>
          </div>
        </div>
      )}
    </div>
  );
}
