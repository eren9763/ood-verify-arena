"use client";

import React, { useState } from "react";
import { AlertTriangle, CheckCircle2, Lock, RotateCcw, Sparkles, ShieldAlert } from "@/components/Icons";
import { GroundTruthCheck, ViolationItem } from "@/types/arena";

interface SudokuBoardProps {
  puzzleState: Record<string, any>;
  board: (string | number | null)[][];
  onChangeBoard: (nextBoard: (string | number | null)[][]) => void;
  groundTruth: GroundTruthCheck | null;
  activeCandidateLabel?: string | null;
  onResetManual: () => void;
  onLoadSolution: () => void;
  onLoadDecoy?: () => void;
}

export default function SudokuBoard({
  puzzleState,
  board,
  onChangeBoard,
  groundTruth,
  activeCandidateLabel,
  onResetManual,
  onLoadSolution,
  onLoadDecoy,
}: SudokuBoardProps) {
  const size: number = puzzleState.size || 4;
  const boxRows: number = puzzleState.box_rows || 2;
  const boxCols: number = puzzleState.box_cols || 2;
  const symbols: (string | number)[] = puzzleState.symbols || [1, 2, 3, 4];
  const initialGrid: (string | number | null)[][] = puzzleState.initial_grid || [];
  const variant: string = puzzleState.variant || "A_standard";
  const tier: string = puzzleState.difficulty_tier || "tier1_standard";
  const isAntiKnight = tier === "tier2_frontier" && variant === "C2_mechanic";

  const [selectedCell, setSelectedCell] = useState<[number, number] | null>(null);

  const cellViolations = new Map<string, ViolationItem[]>();
  if (groundTruth?.violations) {
    for (const v of groundTruth.violations) {
      for (const coord of v.coordinates || []) {
        if (Array.isArray(coord) && coord.length === 2) {
          const key = `${coord[0]}-${coord[1]}`;
          const existing = cellViolations.get(key) || [];
          existing.push(v);
          cellViolations.set(key, existing);
        }
      }
    }
  }

  const handleCellClick = (r: number, c: number) => {
    if (initialGrid[r]?.[c] !== null && initialGrid[r]?.[c] !== undefined) {
      setSelectedCell([r, c]);
      return;
    }
    setSelectedCell([r, c]);
    const currentVal = board[r]?.[c];
    const idx = symbols.findIndex((s) => String(s) === String(currentVal));
    const nextVal = idx === -1 ? symbols[0] : idx === symbols.length - 1 ? null : symbols[idx + 1];
    const nextBoard = board.map((row, ri) =>
      row.map((cell, ci) => (ri === r && ci === c ? nextVal : cell))
    );
    onChangeBoard(nextBoard);
  };

  const handleAssignSymbol = (val: string | number | null) => {
    if (!selectedCell) return;
    const [r, c] = selectedCell;
    if (initialGrid[r]?.[c] !== null && initialGrid[r]?.[c] !== undefined) return;
    const nextBoard = board.map((row, ri) =>
      row.map((cell, ci) => (ri === r && ci === c ? val : cell))
    );
    onChangeBoard(nextBoard);
  };

  const cellDimensions =
    size === 9
      ? "h-9 w-9 sm:h-10 sm:w-10 text-sm rounded-lg"
      : size === 6
      ? "h-12 w-12 sm:h-14 sm:w-14 text-lg rounded-xl"
      : "h-16 w-16 sm:h-20 sm:w-20 text-2xl rounded-xl";

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2.5">
        <div className="flex items-center gap-2">
          <span className="inline-flex h-2.5 w-2.5 rounded-full bg-indigo-500" />
          <span className="text-xs font-semibold text-slate-700">
            {activeCandidateLabel ? `İncelenen: ${activeCandidateLabel}` : `${size}×${size} Etkileşimli Sudoku`}
          </span>
        </div>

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

      {variant === "C2_mechanic" && (
        <div className="flex items-start gap-2.5 rounded-xl border border-rose-200 bg-rose-50/70 px-3.5 py-2.5 text-xs text-rose-900">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600" />
          <div>
            {isAntiKnight ? (
              <>
                <strong className="font-bold">Tier 2 OOD Kuralı (9×9 Anti-Knight / Satranç Atı Yasağı): </strong>
                Aynı rakamlar satrançtaki <strong>at hamlesi</strong> mesafesinde (<code>2&times;1</code> veya <code>1&times;2</code> L-adımı) bulunamaz!
              </>
            ) : (
              <>
                <strong className="font-bold">Tier 1 OOD Kuralı (Yasaklı Yatay Komşuluk): </strong>
                Aynı satırda yatay komşu hücrelerde <code>1</code> ve <code>2</code> yan yana gelemez.
              </>
            )}
          </div>
        </div>
      )}

      <div className="flex flex-col items-center justify-center py-1">
        <div
          className={`grid ${size === 9 ? "gap-1 p-2.5" : "gap-1.5 p-3"} rounded-2xl border-2 border-slate-300 bg-slate-200/80 shadow-inner`}
          style={{
            gridTemplateColumns: `repeat(${size}, minmax(0, 1fr))`,
          }}
        >
          {board.map((row, r) =>
            row.map((val, c) => {
              const isClue = initialGrid[r]?.[c] !== null && initialGrid[r]?.[c] !== undefined;
              const isSelected = selectedCell?.[0] === r && selectedCell?.[1] === c;
              const vList = cellViolations.get(`${r}-${c}`) || [];
              const hasViolation = vList.length > 0;
              const hasKnightViolation = vList.some((v) => v.code === "ANTI_KNIGHT_VIOLATION");

              const rightBoxBorder = (c + 1) % boxCols === 0 && c < size - 1;
              const bottomBoxBorder = (r + 1) % boxRows === 0 && r < size - 1;

              return (
                <div
                  key={`${r}-${c}`}
                  className={`group relative flex items-center justify-center ${
                    rightBoxBorder ? (size === 9 ? "mr-1.5" : "mr-2") : ""
                  } ${bottomBoxBorder ? (size === 9 ? "mb-1.5" : "mb-2") : ""}`}
                >
                  <button
                    type="button"
                    onClick={() => handleCellClick(r, c)}
                    className={`relative flex ${cellDimensions} items-center justify-center font-mono font-bold transition-all ${
                      hasViolation
                        ? "border-2 border-rose-600 bg-rose-50 text-rose-800 shadow-sm ring-2 ring-rose-300"
                        : isSelected
                        ? "border-2 border-indigo-600 bg-white text-indigo-700 shadow-sm"
                        : isClue
                        ? "border border-slate-300 bg-slate-100 text-slate-900"
                        : "border border-slate-200 bg-white text-indigo-600 hover:border-indigo-300"
                    }`}
                  >
                    <span>{val !== null && val !== undefined ? String(val) : ""}</span>

                    {size < 9 && (
                      <span className="pointer-events-none absolute left-1 top-0.5 font-sans text-[9px] font-normal text-slate-400">
                        {r + 1},{c + 1}
                      </span>
                    )}

                    {isClue && !hasViolation && size < 9 && (
                      <Lock className="pointer-events-none absolute bottom-1 right-1 h-2.5 w-2.5 text-slate-400" />
                    )}

                    {hasKnightViolation && (
                      <span className="pointer-events-none absolute -right-1 -top-1 flex h-4 w-4 items-center justify-center rounded-full bg-rose-600 text-[9px] text-white shadow">
                        ♞
                      </span>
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
            })
          )}
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-center gap-1.5 rounded-xl border border-slate-200 bg-slate-50 p-2.5">
        {symbols.map((sym) => (
          <button
            key={String(sym)}
            type="button"
            onClick={() => handleAssignSymbol(sym)}
            className="flex h-8 w-9 items-center justify-center rounded-lg border border-slate-300 bg-white font-mono text-xs font-bold text-slate-800 hover:border-indigo-500 hover:text-indigo-600"
          >
            {String(sym)}
          </button>
        ))}
        <button
          type="button"
          onClick={() => handleAssignSymbol(null)}
          className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-100"
        >
          Temizle
        </button>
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
                ? "Geçerli Çözüm: Tüm kurallar sağlandı."
                : groundTruth.is_old_rule_decoy
                ? `Eski Kural Tuzağı: Standart ${size}×${size} kuralları tam, ancak C2 (${isAntiKnight ? "Anti-Knight" : "Yatay {1,2}"}) kuralı ihlal edildi!`
                : `Kural İhlali (${groundTruth.violations.length} adet)`}
            </span>
          </div>
        </div>
      )}
    </div>
  );
}
