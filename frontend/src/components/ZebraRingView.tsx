"use client";

import React, { useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Home,
  Orbit,
  RotateCcw,
  ShieldAlert,
  Sparkles,
} from "@/components/Icons";
import { GroundTruthCheck, ViolationItem } from "@/types/arena";

export interface ZebraHouseState {
  house: number;
  [attr: string]: any;
}

interface ZebraRingViewProps {
  puzzleState: Record<string, any>;
  houses: ZebraHouseState[];
  onChangeHouses: (nextHouses: ZebraHouseState[]) => void;
  groundTruth: GroundTruthCheck | null;
  activeCandidateLabel?: string | null;
  onResetManual: () => void;
  onLoadSolution: () => void;
  onLoadDecoy?: () => void;
}

export default function ZebraRingView({
  puzzleState,
  houses,
  onChangeHouses,
  groundTruth,
  activeCandidateLabel,
  onResetManual,
  onLoadSolution,
  onLoadDecoy,
}: ZebraRingViewProps) {
  const variant: string = puzzleState.variant || "A_standard";
  const numHouses: number = puzzleState.num_houses || houses.length || 4;
  const isCircular = variant === "C2_mechanic" || puzzleState.topology === "circular";
  const domains: Record<string, string[]> = puzzleState.domains || {
    Color: ["Red", "Blue", "Green", "Yellow"],
    Pet: ["Dog", "Cat", "Bird", "Fish"],
    Drink: ["Tea", "Coffee", "Milk", "Water"],
  };
  const attrKeys = Object.keys(domains);
  const labels: Record<string, string> = puzzleState.attribute_labels || {};
  const clues: { id: number; text: string; rule_scope?: string }[] = puzzleState.clues || [];
  const [showClues, setShowClues] = useState<boolean>(true);

  const violatedClueIds = new Set<number>();
  const houseViolations = new Map<number, ViolationItem[]>();
  let hasC2WrapViolation = false;
  if (groundTruth?.violations) {
    for (const v of groundTruth.violations) {
      if (v.rule_type === "new_mechanic") {
        hasC2WrapViolation = true;
      }
      const m = v.message?.match(/Clue\s+#?(\d+)\s+violated/i);
      if (m) {
        violatedClueIds.add(Number(m[1]));
      }
      for (const hNum of v.coordinates || []) {
        if (typeof hNum === "number") {
          const list = houseViolations.get(hNum) || [];
          list.push(v);
          houseViolations.set(hNum, list);
        }
      }
    }
  }

  const handleAttrChange = (houseIdx: number, attr: string, val: string) => {
    const next = houses.map((h, idx) => (idx === houseIdx ? { ...h, [attr]: val } : h));
    onChangeHouses(next);
  };

  const renderHouseCard = (h: ZebraHouseState, idx: number) => {
    const hNum = h.house || idx + 1;
    const vList = houseViolations.get(hNum) || [];
    const hasViolation = vList.length > 0;
    const oppHouse = ((hNum - 1 + Math.floor(numHouses / 2)) % numHouses) + 1;

    return (
      <div
        key={`house-${hNum}`}
        className={`group relative flex flex-col justify-between rounded-xl border p-3 transition-all ${
          hasViolation
            ? "border-2 border-rose-500 bg-rose-50/80 ring-2 ring-rose-200"
            : "border-slate-200 bg-white shadow-2xs"
        }`}
      >
        <div className="mb-2 flex items-center justify-between border-b border-slate-100 pb-1.5">
          <div className="flex items-center gap-1.5">
            <span className="rounded bg-indigo-600 px-1.5 py-0.5 font-mono text-[11px] font-bold text-white">
              H{hNum}
            </span>
            {isCircular && numHouses === 6 && (
              <span className="text-[10px] font-semibold text-indigo-700">
                Karşı: H{oppHouse}
              </span>
            )}
            {isCircular && numHouses === 4 && (hNum === 1 || hNum === 4) && (
              <span className="text-[10px] font-semibold text-indigo-700">
                {hNum === 1 ? "Sol: H4" : "Sağ: H1"}
              </span>
            )}
          </div>
          <Home className={`h-3.5 w-3.5 ${hasViolation ? "text-rose-500" : "text-slate-400"}`} />
        </div>

        <div className="space-y-1.5">
          {attrKeys.map((attr) => (
            <div key={attr} className="flex flex-col gap-0.5">
              <label className="text-[10px] font-semibold text-slate-400">
                {labels[attr] || attr}
              </label>
              <select
                value={h[attr] || ""}
                onChange={(e) => handleAttrChange(idx, attr, e.target.value)}
                className="w-full rounded-lg border border-slate-200 bg-slate-50 px-2 py-1 text-xs font-medium text-slate-800 outline-none focus:border-indigo-400 focus:bg-white"
              >
                {(domains[attr] || []).map((opt) => (
                  <option key={opt} value={opt}>
                    {opt}
                  </option>
                ))}
              </select>
            </div>
          ))}
        </div>

        {hasViolation && (
          <div className="pointer-events-none invisible absolute -top-2 left-1/2 z-30 w-60 -translate-x-1/2 -translate-y-full rounded-xl bg-slate-900 p-2.5 text-left text-[11px] text-white opacity-0 shadow-xl transition-all group-hover:visible group-hover:opacity-100">
            {vList.map((v, i) => (
              <p key={i} className="leading-relaxed">
                • {v.message}
              </p>
            ))}
          </div>
        )}
      </div>
    );
  };

  // Clockwise ring ordering for 6 houses: Top [H1, H2, H3], Bottom [H6, H5, H4] so H1<->H6 touch on left and H3<->H4 touch on right!
  const ringOrderIndices =
    numHouses === 6 ? [0, 1, 2, 5, 4, 3] : [0, 3, 1, 2];

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2.5">
        <span className="text-xs font-semibold text-slate-700">
          {activeCandidateLabel
            ? `İncelenen: ${activeCandidateLabel}`
            : `${numHouses} Ev × ${attrKeys.length} Özellik (${isCircular ? "Dairesel Halka" : "Doğrusal Sokak"})`}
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

      {/* Visible Numbered Clues Panel ABOVE the Houses */}
      <div className="rounded-xl border border-indigo-200 bg-white shadow-2xs">
        <button
          type="button"
          onClick={() => setShowClues((v) => !v)}
          className="flex w-full items-center justify-between rounded-t-xl bg-indigo-50/70 px-3.5 py-2.5 text-left text-xs font-bold text-indigo-950 hover:bg-indigo-100/70"
        >
          <span>📋 Zorunlu Bulmaca İpuçları ({clues.length} Kısıt — Tümü Sağlanmalı)</span>
          <span className="text-[11px] font-semibold text-indigo-700">
            {showClues ? "▲ Daralt" : "▼ Genişlet"}
          </span>
        </button>
        {showClues && (
          <ol className="max-h-64 space-y-1.5 overflow-y-auto border-t border-indigo-100 p-3 text-xs">
            {clues.map((c) => {
              const isViolated = violatedClueIds.has(c.id);
              return (
                <li
                  key={c.id}
                  className={`rounded-lg border px-2.5 py-1.5 leading-relaxed ${
                    isViolated
                      ? "border-rose-300 bg-rose-50 font-medium text-rose-900"
                      : c.rule_scope === "new_mechanic"
                      ? "border-indigo-200 bg-indigo-50/80 font-medium text-indigo-950"
                      : "border-slate-100 bg-slate-50/80 text-slate-700"
                  }`}
                >
                  <strong
                    className={`font-mono ${
                      isViolated ? "text-rose-700" : "text-indigo-700"
                    }`}
                  >
                    Clue {c.id}:
                  </strong>{" "}
                  {c.text}
                </li>
              );
            })}
          </ol>
        )}
      </div>

      {isCircular ? (
        <div className="rounded-2xl border-2 border-indigo-200 bg-indigo-50/30 p-4">
          <div className="mb-2 flex flex-col items-center">
            <div
              className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-bold ${
                hasC2WrapViolation
                  ? "border-rose-400 bg-rose-50 text-rose-700"
                  : "border-indigo-300 bg-white text-indigo-700"
              }`}
            >
              <Orbit className="h-3.5 w-3.5" />
              <span>
                Dairesel Halka Aktif (Ev 1 ↔ Ev {numHouses}
                {numHouses === 6 ? " • Karşılıklı: 1↔4, 2↔5, 3↔6" : ""})
              </span>
            </div>
          </div>

          <div
            className={`grid gap-3 ${
              numHouses === 6 ? "grid-cols-2 sm:grid-cols-3" : "grid-cols-2"
            }`}
          >
            {ringOrderIndices.map(
              (hIdx) => houses[hIdx] && renderHouseCard(houses[hIdx], hIdx)
            )}
          </div>
        </div>
      ) : (
        <div
          className={`grid gap-2.5 ${
            numHouses === 6 ? "grid-cols-2 sm:grid-cols-3" : "grid-cols-2 sm:grid-cols-4"
          }`}
        >
          {houses.map((h, idx) => renderHouseCard(h, idx))}
        </div>
      )}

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
                ? "Geçerli Çözüm: Tüm ipuçları ve halka geometrisi sağlandı."
                : groundTruth.is_old_rule_decoy
                ? "Eski Kural Tuzağı: Standart ipuçları tam, ancak C2 dairesel geometri kuralları ihlal edildi!"
                : `Kural İhlali (${groundTruth.violations.length} adet)`}
            </span>
          </div>
        </div>
      )}
    </div>
  );
}
