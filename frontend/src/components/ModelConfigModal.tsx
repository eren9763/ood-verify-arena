"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  CheckCircle2,
  ChevronDown,
  Cpu,
  KeyRound,
  Loader2,
  Lock,
  RefreshCw,
  Search,
  Server,
  Sliders,
  Sparkles,
  Wifi,
  X,
  XCircle,
} from "@/components/Icons";
import {
  ListModelsResponse,
  LLMProviderType,
  PROVIDER_CATALOG,
  ProviderConfig,
  ProviderKeysVault,
  TestConnectionResponse,
} from "@/types/arena";

interface ModelConfigModalProps {
  isOpen: boolean;
  onClose: () => void;
  config: ProviderConfig;
  onChangeConfig: (nextConfig: ProviderConfig) => void;
  vault: ProviderKeysVault;
  onChangeVault: (nextVault: ProviderKeysVault) => void;
  apiBaseUrl: string;
}

const VAULT_PROVIDERS: {
  id: Exclude<LLMProviderType, "simulated">;
  title: string;
  placeholder: string;
  defaultPingModel: string;
}[] = [
  {
    id: "openai",
    title: "OpenAI API Key",
    placeholder: "sk-proj-...",
    defaultPingModel: "gpt-4o-mini",
  },
  {
    id: "anthropic",
    title: "Anthropic (Claude) API Key",
    placeholder: "sk-ant-api03-...",
    defaultPingModel: "claude-3-5-haiku-latest",
  },
  {
    id: "gemini",
    title: "Google Gemini API Key",
    placeholder: "AIzaSy...",
    defaultPingModel: "gemini-2.5-flash",
  },
  {
    id: "deepseek",
    title: "DeepSeek API Key",
    placeholder: "sk-...",
    defaultPingModel: "deepseek-chat",
  },
  {
    id: "opensource",
    title: "OpenRouter / vLLM / Ollama Key",
    placeholder: "sk-or-v1-... (or 'ollama' for local)",
    defaultPingModel: "meta-llama/llama-3.3-70b-instruct",
  },
];

interface SearchableModelComboboxProps {
  label: string;
  provider: LLMProviderType;
  selectedModel: string;
  onSelectModel: (modelId: string) => void;
  models: string[];
  isLiveList: boolean;
  isFetching: boolean;
  fetchError?: string | null;
  onFetchLiveModels: () => void;
  disabled?: boolean;
  accentColor?: "indigo" | "emerald";
}

function SearchableModelCombobox({
  label,
  provider,
  selectedModel,
  onSelectModel,
  models,
  isLiveList,
  isFetching,
  fetchError,
  onFetchLiveModels,
  disabled = false,
  accentColor = "indigo",
}: SearchableModelComboboxProps) {
  const [isOpen, setIsOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const datalistId = `datalist-${label.replace(/\s+/g, "-").toLowerCase()}-${provider}`;

  const filteredModels = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return models;
    return models.filter((m) => m.toLowerCase().includes(q));
  }, [models, searchQuery]);

  return (
    <div className="space-y-2">
      {/* Header Row: Label + Live Status Badge + Fetch Live Models Button */}
      <div className="flex flex-wrap items-center justify-between gap-1.5">
        <div className="flex items-center gap-2">
          <label className="text-[11px] font-semibold text-slate-300">{label}</label>
          <span
            className={`rounded-full border px-2 py-0.5 font-mono text-[10px] font-bold ${
              isLiveList
                ? "border-emerald-500/40 bg-emerald-950/70 text-emerald-300"
                : "border-slate-700 bg-slate-950 text-slate-400"
            }`}
          >
            {isLiveList
              ? `Live from API (${models.length} models)`
              : `Fallback Defaults (${models.length})`}
          </span>
        </div>

        {provider !== "simulated" && !disabled && (
          <button
            type="button"
            onClick={onFetchLiveModels}
            disabled={isFetching}
            title="Fetch latest available models directly from provider's /models API endpoint"
            className="inline-flex items-center gap-1.5 rounded-lg border border-indigo-500/40 bg-indigo-950/60 px-2.5 py-1 text-[11px] font-bold text-indigo-200 transition hover:border-indigo-400 hover:bg-indigo-900/70 disabled:opacity-50"
          >
            <RefreshCw className={`h-3 w-3 ${isFetching ? "animate-spin text-indigo-300" : "text-indigo-400"}`} />
            <span>{isFetching ? "Fetching..." : "Fetch Live Models"}</span>
          </button>
        )}
      </div>

      {/* Direct Editable Model ID Input + Dropdown Toggle (Combobox) */}
      <div className="relative">
        <div className="flex items-center gap-1.5">
          <div className="relative flex-1">
            <input
              type="text"
              list={datalistId}
              disabled={disabled}
              value={selectedModel}
              onChange={(e) => onSelectModel(e.target.value)}
              onFocus={() => !disabled && setIsOpen(true)}
              placeholder="Select from list or type any exact model ID (e.g. o3-mini, claude-3-7-sonnet-latest)..."
              className={`w-full rounded-lg border border-slate-700 bg-slate-950 py-2 pl-3 pr-8 font-mono text-xs font-bold text-slate-100 outline-none transition ${
                accentColor === "emerald"
                  ? "focus:border-emerald-400"
                  : "focus:border-indigo-400"
              } disabled:opacity-60`}
            />
            <datalist id={datalistId}>
              {models.slice(0, 150).map((m) => (
                <option key={m} value={m} />
              ))}
            </datalist>
            <button
              type="button"
              disabled={disabled}
              onClick={() => setIsOpen((v) => !v)}
              className="absolute right-2 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-200 disabled:opacity-40"
              aria-label="Toggle model list dropdown"
            >
              <ChevronDown className="h-4 w-4" />
            </button>
          </div>
        </div>

        {/* Searchable Dropdown Popover */}
        {isOpen && !disabled && (
          <div className="absolute left-0 right-0 z-30 mt-1.5 rounded-xl border border-slate-700 bg-slate-950 p-2 shadow-2xl">
            <div className="mb-2 flex items-center gap-2 rounded-lg border border-slate-800 bg-slate-900 px-2.5 py-1.5">
              <Search className="h-3.5 w-3.5 text-slate-400" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder={`Filter ${models.length} models...`}
                className="flex-1 bg-transparent font-mono text-xs text-slate-200 outline-none"
              />
              {searchQuery && (
                <button
                  type="button"
                  onClick={() => setSearchQuery("")}
                  className="text-[10px] text-slate-400 hover:text-slate-200"
                >
                  Clear
                </button>
              )}
              <button
                type="button"
                onClick={() => setIsOpen(false)}
                className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] font-semibold text-slate-300 hover:bg-slate-700"
              >
                Close
              </button>
            </div>

            <div className="max-h-48 overflow-y-auto divide-y divide-slate-900">
              {filteredModels.length === 0 ? (
                <div className="px-3 py-3 text-center text-xs text-slate-400">
                  No preset matches &ldquo;{searchQuery}&rdquo;. You can type any custom Model ID directly in the box above.
                </div>
              ) : (
                filteredModels.map((m) => {
                  const isCurrent = m === selectedModel;
                  return (
                    <button
                      key={m}
                      type="button"
                      onClick={() => {
                        onSelectModel(m);
                        setIsOpen(false);
                        setSearchQuery("");
                      }}
                      className={`flex w-full items-center justify-between px-3 py-1.5 text-left font-mono text-xs transition ${
                        isCurrent
                          ? "bg-indigo-600/30 font-bold text-indigo-200"
                          : "text-slate-300 hover:bg-slate-900 hover:text-white"
                      }`}
                    >
                      <span className="truncate">{m}</span>
                      {isCurrent && (
                        <span className="ml-2 rounded bg-indigo-600 px-1.5 py-0.5 text-[9px] font-bold text-white">
                          ACTIVE
                        </span>
                      )}
                    </button>
                  );
                })
              )}
            </div>
          </div>
        )}
      </div>

      <p className="text-[10px] text-slate-400">
        Tip: Pick from the dropdown OR type/paste any exact model ID directly in the input box.
      </p>

      {fetchError && (
        <div className="rounded-lg border border-rose-500/40 bg-rose-950/50 px-2.5 py-1.5 font-mono text-[11px] text-rose-300">
          ⚠️ {fetchError}
        </div>
      )}
    </div>
  );
}

export default function ModelConfigModal({
  isOpen,
  onClose,
  config,
  onChangeConfig,
  vault,
  onChangeVault,
  apiBaseUrl,
}: ModelConfigModalProps) {
  const [testingProvider, setTestingProvider] = useState<string | null>(null);
  const [testResults, setTestResults] = useState<Record<string, TestConnectionResponse>>({});

  // Per-provider dynamic model lists cached in localStorage (`ood_arena_models_{provider}`)
  const [liveModelsByProvider, setLiveModelsByProvider] = useState<Record<string, string[]>>({});
  const [fetchingProvider, setFetchingProvider] = useState<string | null>(null);
  const [fetchErrors, setFetchErrors] = useState<Record<string, string | null>>({});

  // Load cached live model lists from localStorage on mount
  useEffect(() => {
    const loaded: Record<string, string[]> = {};
    (Object.keys(PROVIDER_CATALOG) as LLMProviderType[]).forEach((prov) => {
      if (prov === "simulated") return;
      try {
        const cached = window.localStorage.getItem(`ood_arena_models_${prov}`);
        if (cached) {
          const parsed = JSON.parse(cached);
          if (Array.isArray(parsed) && parsed.length > 0) {
            loaded[prov] = parsed;
          }
        }
      } catch {
        // ignore storage parse error
      }
    });
    setLiveModelsByProvider(loaded);
  }, []);

  const fetchLiveModelsForProvider = useCallback(
    async (provider: LLMProviderType): Promise<string[] | null> => {
      if (provider === "simulated") return null;
      setFetchingProvider(provider);
      setFetchErrors((prev) => ({ ...prev, [provider]: null }));

      const key = vault[provider];
      const baseUrl =
        provider === "opensource" ? vault.opensource_base_url : undefined;

      try {
        const res = await fetch(`${apiBaseUrl}/api/list-models`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            provider,
            api_key: key || undefined,
            base_url: baseUrl || undefined,
          }),
        });
        if (!res.ok) {
          const errPayload = await res.json().catch(() => ({}));
          throw new Error(
            errPayload.detail || `Failed to fetch models (HTTP ${res.status})`
          );
        }
        const data: ListModelsResponse = await res.json();
        if (Array.isArray(data.models) && data.models.length > 0) {
          setLiveModelsByProvider((prev) => ({
            ...prev,
            [provider]: data.models,
          }));
          try {
            window.localStorage.setItem(
              `ood_arena_models_${provider}`,
              JSON.stringify(data.models)
            );
          } catch {
            // ignore quota errors
          }
          return data.models;
        }
        return null;
      } catch (err: any) {
        setFetchErrors((prev) => ({
          ...prev,
          [provider]: err?.message || "Could not fetch live models from API.",
        }));
        return null;
      } finally {
        setFetchingProvider(null);
      }
    },
    [apiBaseUrl, vault]
  );

  if (!isOpen) return null;

  const getModelsForProvider = (prov: LLMProviderType): { list: string[]; isLive: boolean } => {
    const live = liveModelsByProvider[prov];
    if (live && live.length > 0) {
      return { list: live, isLive: true };
    }
    return {
      list: PROVIDER_CATALOG[prov]?.defaultModels || ["gpt-4o-mini"],
      isLive: false,
    };
  };

  const handleTestKey = async (
    provider: Exclude<LLMProviderType, "simulated">,
    defaultModel: string
  ) => {
    setTestingProvider(provider);
    const key = vault[provider];
    const modelToTest =
      config.solver_provider === provider ? config.solver_model : defaultModel;
    const baseUrl =
      provider === "opensource" ? vault.opensource_base_url : undefined;

    try {
      const res = await fetch(`${apiBaseUrl}/api/test-connection`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          provider,
          model: modelToTest,
          api_key: key || undefined,
          base_url: baseUrl || undefined,
        }),
      });
      const data: TestConnectionResponse = await res.json();
      setTestResults((prev) => ({ ...prev, [provider]: data }));

      // Automatically fetch live models when connection test succeeds!
      if (data.ok) {
        const fetched = await fetchLiveModelsForProvider(provider);
        if (fetched && fetched.length > 0 && config.solver_provider === provider) {
          if (!fetched.includes(config.solver_model)) {
            onChangeConfig({
              ...config,
              solver_model: fetched[0],
              ...(config.use_same_as_judge ? { judge_model: fetched[0] } : {}),
            });
          }
        }
      }
    } catch (err: any) {
      setTestResults((prev) => ({
        ...prev,
        [provider]: {
          ok: false,
          provider,
          model: modelToTest,
          latency_ms: 0,
          message: err?.message || "Cannot reach FastAPI backend.",
        },
      }));
    } finally {
      setTestingProvider(null);
    }
  };

  const handleSolverProviderChange = (prov: LLMProviderType) => {
    const { list } = getModelsForProvider(prov);
    const firstModel = list[0] || "gpt-4o-mini";
    onChangeConfig({
      ...config,
      solver_provider: prov,
      solver_model: firstModel,
      ...(config.use_same_as_judge
        ? { judge_provider: prov, judge_model: firstModel }
        : {}),
    });
  };

  const handleJudgeProviderChange = (prov: LLMProviderType) => {
    const { list } = getModelsForProvider(prov);
    const firstModel = list[0] || "gpt-4o-mini";
    onChangeConfig({
      ...config,
      judge_provider: prov,
      judge_model: firstModel,
    });
  };

  const solverModelsInfo = getModelsForProvider(config.solver_provider);
  const activeJudgeProv = config.use_same_as_judge
    ? config.solver_provider
    : config.judge_provider || config.solver_provider;
  const judgeModelsInfo = getModelsForProvider(activeJudgeProv);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 p-4 backdrop-blur-sm">
      <div className="relative flex max-h-[92vh] w-full max-w-4xl flex-col overflow-hidden rounded-2xl border border-slate-700/90 bg-slate-900 shadow-2xl">
        {/* Modal Header */}
        <div className="flex items-center justify-between border-b border-slate-800 bg-slate-950/80 px-6 py-4">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl border border-indigo-500/40 bg-indigo-950 text-indigo-400">
              <Sliders className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-base font-extrabold text-white">
                Multi-Provider LLM Configuration, Live Model Discovery &amp; API Keys Vault
              </h2>
              <p className="text-xs text-slate-400">
                Fetch live models from OpenAI, Anthropic, Gemini, DeepSeek &amp; OpenRouter/Ollama or type any custom Model ID
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-slate-800 bg-slate-900 p-1.5 text-slate-400 transition hover:border-slate-700 hover:text-white"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* Scrollable Modal Body */}
        <div className="flex-1 space-y-6 overflow-y-auto p-6">
          {/* SECTION 1: Solver & Judge Provider/Model Selection */}
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Cpu className="h-4 w-4 text-indigo-400" />
                <h3 className="text-xs font-bold uppercase tracking-wider text-slate-200">
                  1. Solver &amp; Verifier Model Pairing (Self- vs. Cross-Verification)
                </h3>
              </div>

              <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg border border-indigo-500/30 bg-indigo-950/40 px-3 py-1 text-xs font-semibold text-indigo-200">
                <input
                  type="checkbox"
                  checked={config.use_same_as_judge}
                  onChange={(e) =>
                    onChangeConfig({
                      ...config,
                      use_same_as_judge: e.target.checked,
                      judge_provider: e.target.checked
                        ? config.solver_provider
                        : config.judge_provider || "anthropic",
                      judge_model: e.target.checked
                        ? config.solver_model
                        : config.judge_model || "claude-3-7-sonnet-latest",
                    })
                  }
                  className="rounded border-slate-700 bg-slate-900 text-indigo-600"
                />
                <span>Use same model as Judge (Self-Verification)</span>
              </label>
            </div>

            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              {/* Solver Card */}
              <div className="rounded-xl border border-slate-800/90 bg-slate-900/70 p-3.5">
                <span className="text-[11px] font-bold uppercase tracking-wider text-indigo-300">
                  Candidate Generator (Solver LLM)
                </span>
                <div className="mt-2.5 space-y-3">
                  <div>
                    <label className="text-[11px] font-semibold text-slate-300">
                      Solver Provider
                    </label>
                    <select
                      value={config.solver_provider}
                      onChange={(e) =>
                        handleSolverProviderChange(e.target.value as LLMProviderType)
                      }
                      className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs font-semibold text-slate-100 outline-none focus:border-indigo-400"
                    >
                      {(Object.keys(PROVIDER_CATALOG) as LLMProviderType[]).map((p) => (
                        <option key={p} value={p}>
                          {PROVIDER_CATALOG[p].label}
                        </option>
                      ))}
                    </select>
                  </div>

                  <SearchableModelCombobox
                    label="Solver Model ID"
                    provider={config.solver_provider}
                    selectedModel={config.solver_model}
                    onSelectModel={(nextModel) =>
                      onChangeConfig({
                        ...config,
                        solver_model: nextModel,
                        ...(config.use_same_as_judge ? { judge_model: nextModel } : {}),
                      })
                    }
                    models={solverModelsInfo.list}
                    isLiveList={solverModelsInfo.isLive}
                    isFetching={fetchingProvider === config.solver_provider}
                    fetchError={fetchErrors[config.solver_provider]}
                    onFetchLiveModels={() =>
                      fetchLiveModelsForProvider(config.solver_provider)
                    }
                    accentColor="indigo"
                  />
                </div>
              </div>

              {/* Judge Card */}
              <div
                className={`rounded-xl border p-3.5 ${
                  config.use_same_as_judge
                    ? "border-slate-800/60 bg-slate-900/30 opacity-75"
                    : "border-emerald-500/40 bg-slate-900/70"
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="text-[11px] font-bold uppercase tracking-wider text-emerald-300">
                    Verifier (Neural Judge &amp; SymVerify LLM)
                  </span>
                  <span className="rounded bg-slate-950 px-2 py-0.5 font-mono text-[10px] text-slate-400">
                    {config.use_same_as_judge ? "Self-Verification" : "Cross-Verification"}
                  </span>
                </div>

                <div className="mt-2.5 space-y-3">
                  <div>
                    <label className="text-[11px] font-semibold text-slate-300">
                      Judge Provider
                    </label>
                    <select
                      disabled={config.use_same_as_judge}
                      value={activeJudgeProv}
                      onChange={(e) =>
                        handleJudgeProviderChange(e.target.value as LLMProviderType)
                      }
                      className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs font-semibold text-slate-100 outline-none focus:border-emerald-400 disabled:opacity-60"
                    >
                      {(Object.keys(PROVIDER_CATALOG) as LLMProviderType[]).map((p) => (
                        <option key={p} value={p}>
                          {PROVIDER_CATALOG[p].label}
                        </option>
                      ))}
                    </select>
                  </div>

                  <SearchableModelCombobox
                    label="Judge Model ID"
                    provider={activeJudgeProv}
                    selectedModel={
                      config.use_same_as_judge
                        ? config.solver_model
                        : config.judge_model || config.solver_model
                    }
                    onSelectModel={(nextModel) =>
                      onChangeConfig({
                        ...config,
                        judge_model: nextModel,
                      })
                    }
                    models={judgeModelsInfo.list}
                    isLiveList={judgeModelsInfo.isLive}
                    isFetching={fetchingProvider === activeJudgeProv}
                    fetchError={fetchErrors[activeJudgeProv]}
                    onFetchLiveModels={() => fetchLiveModelsForProvider(activeJudgeProv)}
                    disabled={config.use_same_as_judge}
                    accentColor="emerald"
                  />
                </div>
              </div>
            </div>
          </div>

          {/* SECTION 2: Execution & Batch Benchmark Parameters */}
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
            <div className="mb-3 flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-cyan-400" />
              <h3 className="text-xs font-bold uppercase tracking-wider text-slate-200">
                2. Benchmark Sampling &amp; Multi-Seed Batch Settings
              </h3>
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
              {/* Candidates N */}
              <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-3">
                <label className="text-[11px] font-semibold text-slate-300">
                  Candidate Pool Size (N)
                </label>
                <div className="mt-2 flex gap-2">
                  {[2, 4, 8].map((nVal) => (
                    <button
                      key={nVal}
                      type="button"
                      onClick={() => onChangeConfig({ ...config, num_candidates: nVal })}
                      className={`flex-1 rounded-lg border py-1.5 font-mono text-xs font-bold transition ${
                        config.num_candidates === nVal
                          ? "border-indigo-400 bg-indigo-600 text-white"
                          : "border-slate-700 bg-slate-950 text-slate-400 hover:text-slate-200"
                      }`}
                    >
                      N={nVal}
                    </button>
                  ))}
                </div>
              </div>

              {/* Temperature */}
              <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-3">
                <div className="flex items-center justify-between text-[11px] font-semibold text-slate-300">
                  <span>Solver Temperature</span>
                  <span className="font-mono text-indigo-300">
                    {config.temperature.toFixed(1)}
                  </span>
                </div>
                <input
                  type="range"
                  min={0.0}
                  max={1.0}
                  step={0.1}
                  value={config.temperature}
                  onChange={(e) =>
                    onChangeConfig({ ...config, temperature: parseFloat(e.target.value) })
                  }
                  className="mt-3 w-full accent-indigo-500"
                />
              </div>

              {/* Multi-Seed Batch Runs (K) */}
              <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-3">
                <label className="text-[11px] font-semibold text-slate-300">
                  Batch Seeds (K Runs)
                </label>
                <div className="mt-2 flex gap-1.5">
                  {[1, 3, 5, 10].map((kVal) => (
                    <button
                      key={kVal}
                      type="button"
                      onClick={() => onChangeConfig({ ...config, num_runs: kVal })}
                      className={`flex-1 rounded-lg border py-1.5 font-mono text-xs font-bold transition ${
                        config.num_runs === kVal
                          ? "border-emerald-400 bg-emerald-600 text-white"
                          : "border-slate-700 bg-slate-950 text-slate-400 hover:text-slate-200"
                      }`}
                    >
                      {kVal}x
                    </button>
                  ))}
                </div>
              </div>
            </div>
          </div>

          {/* SECTION 3: API Keys Vault (Browser localStorage only) */}
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <KeyRound className="h-4 w-4 text-emerald-400" />
                <h3 className="text-xs font-bold uppercase tracking-wider text-slate-200">
                  3. API Keys Vault (Stored Strictly in Browser LocalStorage)
                </h3>
              </div>
              <span className="inline-flex items-center gap-1 text-[11px] text-slate-400">
                <Lock className="h-3 w-3 text-emerald-400" />
                Testing a key automatically fetches &amp; caches live models
              </span>
            </div>

            <div className="space-y-3">
              {VAULT_PROVIDERS.map((item) => {
                const testRes = testResults[item.id];
                const isTesting = testingProvider === item.id;
                const isFetchingModels = fetchingProvider === item.id;
                const liveList = liveModelsByProvider[item.id];

                return (
                  <div
                    key={item.id}
                    className="rounded-xl border border-slate-800/90 bg-slate-900/60 p-3"
                  >
                    <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
                      <div className="flex w-60 items-center justify-between pr-2">
                        <span className="text-xs font-bold text-slate-200">
                          {item.title}
                        </span>
                        {liveList && liveList.length > 0 && (
                          <span className="rounded bg-emerald-950/80 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-emerald-300">
                            {liveList.length} models
                          </span>
                        )}
                      </div>
                      <input
                        type="password"
                        value={vault[item.id] || ""}
                        onChange={(e) =>
                          onChangeVault({ ...vault, [item.id]: e.target.value })
                        }
                        placeholder={item.placeholder}
                        className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 font-mono text-xs text-slate-100 outline-none focus:border-indigo-400"
                      />
                      <button
                        type="button"
                        onClick={() => handleTestKey(item.id, item.defaultPingModel)}
                        disabled={isTesting || isFetchingModels}
                        className="inline-flex items-center justify-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-semibold text-slate-200 transition hover:border-indigo-400 hover:bg-slate-700 disabled:opacity-50"
                      >
                        {isTesting || isFetchingModels ? (
                          <Loader2 className="h-3.5 w-3.5 animate-spin text-indigo-400" />
                        ) : (
                          <Wifi className="h-3.5 w-3.5 text-emerald-400" />
                        )}
                        <span>Test &amp; Fetch Models</span>
                      </button>
                    </div>

                    {item.id === "opensource" && (
                      <div className="mt-2 flex flex-col gap-2 border-t border-slate-800/80 pt-2 sm:flex-row sm:items-center">
                        <span className="flex w-60 items-center gap-1.5 text-[11px] font-medium text-slate-400">
                          <Server className="h-3 w-3 text-purple-400" />
                          OpenAI-Compatible Base URL:
                        </span>
                        <input
                          type="text"
                          value={vault.opensource_base_url || ""}
                          onChange={(e) =>
                            onChangeVault({
                              ...vault,
                              opensource_base_url: e.target.value,
                            })
                          }
                          placeholder="https://openrouter.ai/api/v1  or  http://localhost:11434/v1"
                          className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-1 font-mono text-xs text-purple-200 outline-none focus:border-purple-400"
                        />
                      </div>
                    )}

                    {testRes && (
                      <div
                        className={`mt-2 flex items-center justify-between gap-2 rounded-lg px-2.5 py-1 text-[11px] ${
                          testRes.ok
                            ? "bg-emerald-950/60 text-emerald-300"
                            : "bg-rose-950/60 text-rose-300"
                        }`}
                      >
                        <div className="flex items-center gap-2">
                          {testRes.ok ? (
                            <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-emerald-400" />
                          ) : (
                            <XCircle className="h-3.5 w-3.5 shrink-0 text-rose-400" />
                          )}
                          <span className="font-mono">{testRes.message}</span>
                        </div>
                        {testRes.ok && liveList && liveList.length > 0 && (
                          <span className="font-mono text-[10px] font-bold text-emerald-400">
                            ✓ Synced {liveList.length} live models
                          </span>
                        )}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </div>
        </div>

        {/* Modal Footer */}
        <div className="flex items-center justify-between border-t border-slate-800 bg-slate-950/90 px-6 py-3.5">
          <div className="text-xs text-slate-400">
            Active Pairing:{" "}
            <strong className="font-mono text-indigo-300">
              {config.solver_provider}/{config.solver_model}
            </strong>{" "}
            →{" "}
            <strong className="font-mono text-emerald-300">
              {config.use_same_as_judge
                ? `${config.solver_provider}/${config.solver_model} (Self)`
                : `${config.judge_provider}/${config.judge_model} (Cross)`}
            </strong>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-xl bg-indigo-600 px-5 py-2 text-xs font-bold text-white shadow-lg transition hover:bg-indigo-500"
          >
            Save &amp; Return to Arena
          </button>
        </div>
      </div>
    </div>
  );
}
