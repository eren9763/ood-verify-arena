import json
import os
import re
import time
from typing import Any, Dict, List, Optional, Tuple

import httpx

try:
    from openai import OpenAI
except ImportError:
    OpenAI = None  # type: ignore


PROVIDER_DEFAULT_BASE_URLS: Dict[str, str] = {
    "openai": "https://api.openai.com/v1",
    "deepseek": "https://api.deepseek.com",
    "opensource": "https://openrouter.ai/api/v1",
}

PROVIDER_ENV_KEYS: Dict[str, str] = {
    "openai": "OPENAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "gemini": "GEMINI_API_KEY",
    "deepseek": "DEEPSEEK_API_KEY",
    "opensource": "OPENROUTER_API_KEY",
}

OPENAI_EXCLUDED_SUBSTRINGS = (
    "embedding",
    "whisper",
    "tts",
    "dall-e",
    "moderation",
    "audio",
    "realtime",
    "transcribe",
    "babbage",
    "davinci",
    "canary",
    "sora",
    "omni-moderation",
    "text-embedding",
)


def add_usage(total: Optional[Dict[str, Any]], tel: Dict[str, Any]) -> Dict[str, Any]:
    """Adds one request's tokens and cost to a running total (None starts a new one)."""
    keys = ("prompt_tokens", "completion_tokens", "reasoning_tokens", "cost_usd")
    return {k: ((total or {}).get(k) or 0) + (tel.get(k) or 0) for k in keys}


def strip_reasoning_and_fences(text: str) -> str:
    """
    Removes <think>...</think> reasoning blocks (e.g. DeepSeek-R1 / QwQ)
    and Markdown code fences (```json ... ``` or ```python ... ```).
    """
    cleaned = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()
    fence_match = re.search(r"```(?:json|python)?\s*(.*?)```", cleaned, flags=re.DOTALL)
    if fence_match:
        return fence_match.group(1).strip()
    return cleaned


def extract_json_payload(text: str) -> Any:
    """
    Robustly extracts a JSON object or array from an LLM response string.
    """
    cleaned = strip_reasoning_and_fences(text)
    try:
        return json.loads(cleaned)
    except Exception:
        obj_match = re.search(r"(\{.*\}|\[.*\])", cleaned, flags=re.DOTALL)
        if obj_match:
            return json.loads(obj_match.group(1))
        raise


def _is_reasoning_model(model: str) -> bool:
    """
    Identifies reasoning models (e.g. OpenAI o1, o3, o4, gpt-5, gpt-6 reasoning variants, deepseek-reasoner)
    that require max_completion_tokens or reject non-default temperature.
    """
    m = model.lower().strip()
    if any(m.startswith(prefix) for prefix in ("o1", "o3", "o4", "gpt-5", "gpt-6")):
        return True
    if any(
        tag in m
        for tag in (
            "/o1",
            "/o3",
            "/o4",
            "/gpt-5",
            "/gpt-6",
            "reasoner",
            "deepseek-r1",
            "-sol",
            "thinking",
            "qwq",
        )
    ):
        return True
    return False


def build_solver_prompts(engine: Any, puzzle_state: Dict[str, Any]) -> Tuple[str, str, str]:
    """
    Constructs the exact (system_prompt, user_prompt, full_raw_solver_prompt) sent to the Solver LLM.
    Never reads or touches `solution`, `old_rule_decoy_solution`, or any answer key.
    """
    game = puzzle_state["game"]
    prompt_text = engine.to_prompt(puzzle_state)

    if game == "sudoku":
        size = puzzle_state["size"]
        schema_hint = (
            f'Return strict JSON with keys: "reasoning" (short string) and '
            f'"solution" (a {size}x{size} 2D JSON array of symbols from {puzzle_state["symbols"]}).'
        )
    elif game == "battleship":
        size = puzzle_state["size"]
        schema_hint = (
            f'Return strict JSON with keys: "reasoning" (short string) and '
            f'"solution" (a {size}x{size} 2D JSON array of integers 0 and 1).'
        )
    else:
        num_houses = puzzle_state.get("num_houses", 4)
        attr_keys = ["house"] + list(puzzle_state["domains"].keys())
        schema_hint = (
            f'Return strict JSON with keys: "reasoning" (short string) and '
            f'"solution" (a JSON array of {num_houses} objects for houses 1..{num_houses}, '
            f"each with exact keys {attr_keys})."
        )

    system_prompt = (
        "You are an expert logical and mathematical puzzle solver being benchmarked in OOD-Verify Arena. "
        "Read all active rules carefully—especially any modified mechanic shifts—and output valid JSON only."
    )
    user_prompt = f"{prompt_text}\n\n{schema_hint}"
    full_raw_prompt = f"[SYSTEM]\n{system_prompt}\n\n[USER]\n{user_prompt}"
    return system_prompt, user_prompt, full_raw_prompt


def check_prompt_no_leakage(raw_prompt: str, puzzle_state: Dict[str, Any]) -> bool:
    """
    Programmatic audit guard verifying that neither `solution` nor `old_rule_decoy_solution`
    (nor serialized house/row answer keys) appears anywhere in `raw_prompt`.
    Returns True iff zero ground-truth leakage is detected.
    """
    if not raw_prompt:
        return True

    forbidden_markers = ["old_rule_decoy_solution", '"ground_truth"']
    for marker in forbidden_markers:
        if marker in raw_prompt:
            return False

    for secret_key in ("solution", "old_rule_decoy_solution"):
        secret_obj = puzzle_state.get(secret_key)
        if secret_obj is None:
            continue

        candidates_serialized = {
            json.dumps(secret_obj),
            json.dumps(secret_obj, separators=(",", ":")),
            json.dumps(secret_obj, ensure_ascii=False),
            json.dumps(secret_obj, ensure_ascii=False, separators=(",", ":")),
            repr(secret_obj),
        }
        for s_str in candidates_serialized:
            if len(s_str) > 4 and s_str in raw_prompt:
                return False

        # Additional structural row/object checks
        if puzzle_state.get("game") == "zebra" and isinstance(secret_obj, list):
            for house_dict in secret_obj:
                if isinstance(house_dict, dict):
                    for h_ser in (
                        json.dumps(house_dict),
                        json.dumps(house_dict, separators=(",", ":")),
                        repr(house_dict),
                    ):
                        if len(h_ser) > 8 and h_ser in raw_prompt:
                            return False
        elif puzzle_state.get("game") in ("sudoku", "battleship") and isinstance(secret_obj, list):
            # Ensure the full solved board formatted as prompt rows is not present
            if secret_obj and all(isinstance(r, list) for r in secret_obj):
                solved_rows_block = "\n".join(
                    f"Row {r_i + 1}: " + " ".join(str(cell) for cell in row)
                    for r_i, row in enumerate(secret_obj)
                )
                if len(solved_rows_block) > 10 and solved_rows_block in raw_prompt:
                    return False

    return True


def get_actual_grid_or_size(puzzle_state: Dict[str, Any]) -> str:
    """Returns human-readable board dimensions, e.g. '9x9', '8x8', '6x5'."""
    game = puzzle_state.get("game")
    if game in ("sudoku", "battleship"):
        sz = puzzle_state.get("size", 4)
        return f"{sz}x{sz}"
    num_h = puzzle_state.get("num_houses", 4)
    num_a = len(puzzle_state.get("domains", {}))
    return f"{num_h}x{num_a}"


def list_provider_models(
    provider: str,
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
) -> List[str]:
    """
    Dynamically fetches available chat/generation models directly from the selected provider's API.
    Never logs or persists the API key.
    """
    router = MultiProviderLLMRouter()
    resolved_key = router.resolve_api_key(provider, api_key)

    if provider == "simulated":
        return ["mind-the-gap-simulator-v2"]

    if provider in ("openai", "anthropic", "gemini", "deepseek") and not resolved_key:
        raise ValueError(f"{provider.capitalize()} API key is required to fetch live models.")

    with httpx.Client(timeout=20.0) as client:
        if provider == "openai":
            if not resolved_key:
                raise ValueError("OpenAI API key is required to fetch live models.")
            resp = client.get(
                "https://api.openai.com/v1/models",
                headers={"Authorization": f"Bearer {resolved_key}"},
            )
            if resp.status_code in (401, 403):
                raise PermissionError("Invalid or unauthorized OpenAI API key.")
            if resp.status_code >= 400:
                raise RuntimeError(f"OpenAI /v1/models returned HTTP {resp.status_code}")

            data = resp.json().get("data", [])
            filtered: List[Tuple[int, str]] = []
            for item in data:
                mid = str(item.get("id", "")).strip()
                if not mid:
                    continue
                low = mid.lower()
                if any(ex in low for ex in OPENAI_EXCLUDED_SUBSTRINGS):
                    continue
                created = int(item.get("created", 0) or 0)
                filtered.append((created, mid))

            def _openai_sort_key(entry: Tuple[int, str]) -> Tuple[int, int, str]:
                created_ts, m_id = entry
                low = m_id.lower()
                priority = 0
                if any(low.startswith(p) for p in ("gpt-5", "o4", "o3", "gpt-4.5", "gpt-4.1", "gpt-4o", "o1")):
                    priority = 1
                return (priority, created_ts, m_id)

            filtered.sort(key=_openai_sort_key, reverse=True)
            seen = set()
            result: List[str] = []
            for _, mid in filtered:
                if mid not in seen:
                    seen.add(mid)
                    result.append(mid)
            return result

        elif provider == "anthropic":
            if not resolved_key:
                raise ValueError("Anthropic API key is required to fetch live models.")
            resp = client.get(
                "https://api.anthropic.com/v1/models",
                headers={
                    "x-api-key": resolved_key,
                    "anthropic-version": "2023-06-01",
                },
            )
            if resp.status_code in (401, 403):
                raise PermissionError("Invalid or unauthorized Anthropic API key.")
            if resp.status_code >= 400:
                raise RuntimeError(f"Anthropic /v1/models returned HTTP {resp.status_code}")

            data = resp.json().get("data", [])
            items = sorted(
                data,
                key=lambda x: str(x.get("created_at", "")),
                reverse=True,
            )
            models = [str(item.get("id", "")).strip() for item in items if item.get("id")]
            return models

        elif provider == "gemini":
            if not resolved_key:
                raise ValueError("Google Gemini API key is required to fetch live models.")
            resp = client.get(
                "https://generativelanguage.googleapis.com/v1beta/models",
                params={"key": resolved_key, "pageSize": 100},
            )
            if resp.status_code in (400, 401, 403):
                raise PermissionError("Invalid or unauthorized Google Gemini API key.")
            if resp.status_code >= 400:
                raise RuntimeError(f"Gemini /v1beta/models returned HTTP {resp.status_code}")

            raw_models = resp.json().get("models", [])
            gemini_ids: List[str] = []
            for m in raw_models:
                methods = m.get("supportedGenerationMethods", []) or []
                if "generateContent" not in methods:
                    continue
                name = str(m.get("name", "")).strip()
                if name.startswith("models/"):
                    name = name[len("models/") :]
                if name:
                    gemini_ids.append(name)

            gemini_ids.sort(
                key=lambda x: (
                    2 if "2.5" in x or "3." in x else (1 if "2.0" in x else 0),
                    x,
                ),
                reverse=True,
            )
            return gemini_ids

        elif provider == "deepseek":
            if not resolved_key:
                raise ValueError("DeepSeek API key is required to fetch live models.")
            resp = client.get(
                "https://api.deepseek.com/models",
                headers={"Authorization": f"Bearer {resolved_key}"},
            )
            if resp.status_code in (401, 403):
                raise PermissionError("Invalid or unauthorized DeepSeek API key.")
            if resp.status_code >= 400:
                raise RuntimeError(f"DeepSeek /models returned HTTP {resp.status_code}")

            data = resp.json().get("data", [])
            models = [str(item.get("id", "")).strip() for item in data if item.get("id")]
            return models

        elif provider in ("opensource", "openrouter", "custom"):
            target_base = (
                base_url.strip()
                if base_url and base_url.strip()
                else PROVIDER_DEFAULT_BASE_URLS["opensource"]
            ).rstrip("/")
            headers: Dict[str, str] = {}
            if resolved_key:
                headers["Authorization"] = f"Bearer {resolved_key}"

            resp = client.get(f"{target_base}/models", headers=headers)
            if resp.status_code in (401, 403):
                raise PermissionError(f"Unauthorized API key for endpoint {target_base}/models.")
            if resp.status_code >= 400:
                raise RuntimeError(f"Endpoint {target_base}/models returned HTTP {resp.status_code}")

            payload = resp.json()
            raw_list = payload.get("data", payload.get("models", []))
            if not isinstance(raw_list, list):
                raw_list = []
            models = sorted(
                {
                    str(item.get("id") or item.get("name") or "").strip()
                    for item in raw_list
                    if isinstance(item, dict) and (item.get("id") or item.get("name"))
                }
            )
            return models

        else:
            raise ValueError(f"Unsupported provider '{provider}'")


class MultiProviderLLMRouter:
    """
    Unified synchronous/REST LLM Client supporting:
      1) OpenAI (including o1/o3/o4/gpt-5 reasoning models & standard chat models)
      2) Anthropic Claude
      3) Google Gemini
      4) DeepSeek
      5) Open-Source / OpenAI-Compatible (OpenRouter, Ollama, vLLM, Groq)
    Never logs or persists API keys.
    """

    # Experiment-wide settings, set once by run_experiment.py (the dashboard leaves them off).
    # OpenRouter's unified `reasoning` parameter, e.g. {"effort": "low"}, sent with every
    # OpenRouter request so all models think at the same level.
    openrouter_reasoning: Optional[Dict[str, Any]] = None
    # Lower bound for max_tokens so a model's thinking does not cut off its JSON answer.
    min_max_tokens: int = 0
    # Providers bill a request even if we stop waiting, so give slow thinking models time.
    request_timeout_s: float = 90.0

    def resolve_api_key(self, provider: str, explicit_key: Optional[str]) -> Optional[str]:
        if explicit_key and explicit_key.strip():
            return explicit_key.strip()
        env_var = PROVIDER_ENV_KEYS.get(provider)
        if env_var:
            return os.environ.get(env_var)
        return None

    def complete_with_telemetry(
        self,
        provider: str,
        model: str,
        system_prompt: str,
        user_prompt: str,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        temperature: float = 0.7,
        json_mode: bool = False,
        max_tokens: int = 1200,
        retries: int = 2,
    ) -> Dict[str, Any]:
        """
        Executes a live external LLM API request and returns full raw telemetry:
          {
            "content": str,
            "actual_model": str,
            "latency_ms": int,
            "prompt_tokens": Optional[int],
            "completion_tokens": Optional[int],
            "reasoning_tokens": Optional[int],
          }
        Failed requests (network errors, rate limits) are retried `retries` times with
        2s, 4s, ... backoff before the error is raised. Never falls back to simulated data.
        """
        if provider == "simulated":
            raise ValueError("Cannot call live LLM API with provider='simulated'.")

        resolved_key = self.resolve_api_key(provider, api_key)
        for attempt in range(retries + 1):
            if attempt:
                time.sleep(2 ** attempt)
            t0 = time.perf_counter()
            try:
                if provider == "anthropic":
                    res = self._call_anthropic(
                        model=model,
                        system_prompt=system_prompt,
                        user_prompt=user_prompt,
                        api_key=resolved_key,
                        temperature=temperature,
                        max_tokens=max_tokens,
                    )
                elif provider == "gemini":
                    res = self._call_gemini(
                        model=model,
                        system_prompt=system_prompt,
                        user_prompt=user_prompt,
                        api_key=resolved_key,
                        temperature=temperature,
                        json_mode=json_mode,
                        max_tokens=max_tokens,
                    )
                else:
                    effective_base_url = (
                        base_url.strip()
                        if base_url and base_url.strip()
                        else PROVIDER_DEFAULT_BASE_URLS.get(provider, "https://api.openai.com/v1")
                    )
                    res = self._call_openai_compatible(
                        provider=provider,
                        model=model,
                        system_prompt=system_prompt,
                        user_prompt=user_prompt,
                        api_key=resolved_key,
                        base_url=effective_base_url,
                        temperature=temperature,
                        json_mode=json_mode,
                        max_tokens=max_tokens,
                    )
            except Exception:
                if attempt == retries:
                    raise
                continue
            res["latency_ms"] = max(1, int((time.perf_counter() - t0) * 1000))
            return res
        raise RuntimeError("unreachable")

    def complete(
        self,
        provider: str,
        model: str,
        system_prompt: str,
        user_prompt: str,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        temperature: float = 0.7,
        json_mode: bool = False,
        max_tokens: int = 1200,
        retries: int = 2,
    ) -> str:
        res = self.complete_with_telemetry(
            provider=provider,
            model=model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            api_key=api_key,
            base_url=base_url,
            temperature=temperature,
            json_mode=json_mode,
            max_tokens=max_tokens,
            retries=retries,
        )
        return res["content"]

    def _extract_openai_sdk_telemetry(self, resp: Any, requested_model: str) -> Dict[str, Any]:
        content = resp.choices[0].message.content or ""
        actual_model = getattr(resp, "model", None) or requested_model
        usage = getattr(resp, "usage", None)
        p_tok = getattr(usage, "prompt_tokens", None) if usage is not None else None
        c_tok = getattr(usage, "completion_tokens", None) if usage is not None else None
        r_tok = None
        if usage is not None:
            details = getattr(usage, "completion_tokens_details", None)
            if details is not None:
                r_tok = getattr(details, "reasoning_tokens", None)
            if r_tok is None:
                r_tok = getattr(usage, "reasoning_tokens", None)
        return {
            "content": content,
            "actual_model": str(actual_model),
            "prompt_tokens": int(p_tok) if p_tok is not None else None,
            "completion_tokens": int(c_tok) if c_tok is not None else None,
            "reasoning_tokens": int(r_tok) if r_tok is not None else None,
            "cost_usd": getattr(usage, "cost", None),  # what OpenRouter billed for this request
        }

    def _call_openai_compatible(
        self,
        provider: str,
        model: str,
        system_prompt: str,
        user_prompt: str,
        api_key: Optional[str],
        base_url: str,
        temperature: float,
        json_mode: bool,
        max_tokens: int,
    ) -> Dict[str, Any]:
        is_local = "localhost" in base_url or "127.0.0.1" in base_url
        effective_key = api_key or ("ollama-local" if is_local else None)
        if not effective_key:
            raise ValueError(f"Missing API key for provider '{provider}' ({model}).")
        max_tokens = max(max_tokens, self.min_max_tokens)
        reasoning = self.openrouter_reasoning if "openrouter.ai" in base_url else None

        is_reasoning = _is_reasoning_model(model)
        is_openai_reasoning = provider == "openai" and (
            is_reasoning
            or any(model.lower().strip().startswith(p) for p in ("o1", "o3", "o4", "gpt-5", "gpt-6"))
        )

        if OpenAI is not None:
            client = OpenAI(api_key=effective_key, base_url=base_url, timeout=self.request_timeout_s)
            kwargs: Dict[str, Any] = {
                "model": model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            }
            if is_openai_reasoning:
                kwargs["max_completion_tokens"] = max_tokens
            else:
                kwargs["max_tokens"] = max_tokens

            if not is_reasoning:
                kwargs["temperature"] = temperature
                if json_mode and provider == "openai":
                    kwargs["response_format"] = {"type": "json_object"}
            if reasoning:
                kwargs["extra_body"] = {"reasoning": reasoning}

            try:
                resp = client.chat.completions.create(**kwargs)
                return self._extract_openai_sdk_telemetry(resp, model)
            except Exception as first_err:
                err_str = str(first_err).lower()
                if any(
                    param in err_str
                    for param in ("temperature", "max_tokens", "max_completion_tokens", "response_format")
                ):
                    retry_kwargs: Dict[str, Any] = {
                        "model": model,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                    }
                    capped_budget = min(max_tokens, 4096) if ("maximum" in err_str or "too large" in err_str) else max_tokens
                    if "max_tokens" in err_str and "max_completion_tokens" not in kwargs:
                        retry_kwargs["max_completion_tokens"] = capped_budget
                    elif "max_completion_tokens" in err_str:
                        retry_kwargs["max_tokens"] = capped_budget
                    else:
                        if is_openai_reasoning:
                            retry_kwargs["max_completion_tokens"] = capped_budget
                        else:
                            retry_kwargs["max_tokens"] = capped_budget
                    if reasoning:
                        retry_kwargs["extra_body"] = {"reasoning": reasoning}
                    resp = client.chat.completions.create(**retry_kwargs)
                    return self._extract_openai_sdk_telemetry(resp, model)
                raise

        # Direct httpx execution
        url = base_url.rstrip("/") + "/chat/completions"
        headers = {
            "Authorization": f"Bearer {effective_key}",
            "Content-Type": "application/json",
        }
        payload: Dict[str, Any] = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        if is_openai_reasoning:
            payload["max_completion_tokens"] = max_tokens
        else:
            payload["max_tokens"] = max_tokens
        if not is_reasoning:
            payload["temperature"] = temperature
        if reasoning:
            payload["reasoning"] = reasoning

        with httpx.Client(timeout=self.request_timeout_s) as client:
            r = client.post(url, headers=headers, json=payload)
            if r.status_code == 400 and ("temperature" in r.text or "max_tokens" in r.text or "max_completion_tokens" in r.text):
                payload.pop("temperature", None)
                if "max_tokens" in payload:
                    payload["max_completion_tokens"] = payload.pop("max_tokens")
                elif "max_completion_tokens" in payload and "max_completion_tokens" in r.text:
                    payload["max_tokens"] = min(4096, payload.pop("max_completion_tokens"))
                r = client.post(url, headers=headers, json=payload)
            r.raise_for_status()
            data = r.json()
            u = data.get("usage") or {}
            details = u.get("completion_tokens_details") or {}
            r_tok = details.get("reasoning_tokens", u.get("reasoning_tokens"))
            return {
                "content": data["choices"][0]["message"].get("content") or "",
                "actual_model": str(data.get("model") or model),
                "prompt_tokens": u.get("prompt_tokens"),
                "completion_tokens": u.get("completion_tokens"),
                "reasoning_tokens": r_tok,
            }

    def _call_anthropic(
        self,
        model: str,
        system_prompt: str,
        user_prompt: str,
        api_key: Optional[str],
        temperature: float,
        max_tokens: int,
    ) -> Dict[str, Any]:
        if not api_key:
            raise ValueError("Missing Anthropic API key.")
        url = "https://api.anthropic.com/v1/messages"
        headers = {
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        payload = {
            "model": model,
            "max_tokens": min(max_tokens, 8192),
            "temperature": min(1.0, max(0.0, temperature)),
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_prompt}],
        }
        with httpx.Client(timeout=self.request_timeout_s) as client:
            r = client.post(url, headers=headers, json=payload)
            if r.status_code >= 400:
                raise RuntimeError(f"Anthropic API error ({r.status_code}): {r.text[:240]}")
            data = r.json()
            content_blocks = data.get("content", [])
            texts = [b.get("text", "") for b in content_blocks if b.get("type") == "text"]
            u = data.get("usage") or {}
            return {
                "content": "\n".join(texts),
                "actual_model": str(data.get("model") or model),
                "prompt_tokens": u.get("input_tokens"),
                "completion_tokens": u.get("output_tokens"),
                "reasoning_tokens": None,
            }

    def _call_gemini(
        self,
        model: str,
        system_prompt: str,
        user_prompt: str,
        api_key: Optional[str],
        temperature: float,
        json_mode: bool,
        max_tokens: int,
    ) -> Dict[str, Any]:
        if not api_key:
            raise ValueError("Missing Google Gemini API key.")
        clean_model = model.replace("models/", "")
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{clean_model}:generateContent"
        generation_config: Dict[str, Any] = {
            "temperature": temperature,
            "maxOutputTokens": max_tokens,
        }
        if json_mode:
            generation_config["responseMimeType"] = "application/json"

        payload: Dict[str, Any] = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": generation_config,
        }
        with httpx.Client(timeout=self.request_timeout_s) as client:
            r = client.post(url, params={"key": api_key}, json=payload)
            if r.status_code >= 400:
                raise RuntimeError(f"Gemini API error ({r.status_code}): {r.text[:240]}")
            data = r.json()
            candidates = data.get("candidates", [])
            if not candidates:
                raise RuntimeError(f"Gemini returned empty candidates list: {json.dumps(data)[:200]}")
            parts = candidates[0].get("content", {}).get("parts", [])
            u = data.get("usageMetadata") or {}
            return {
                "content": "\n".join(p.get("text", "") for p in parts if "text" in p),
                "actual_model": str(data.get("modelVersion") or clean_model),
                "prompt_tokens": u.get("promptTokenCount"),
                "completion_tokens": u.get("candidatesTokenCount"),
                "reasoning_tokens": u.get("thoughtsTokenCount"),
            }

    def test_connection(
        self,
        provider: str,
        model: str,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
    ) -> Tuple[bool, int, str]:
        t0 = time.perf_counter()
        if provider == "simulated":
            return True, 2, "Deterministic Research Simulator is active and ready."
        try:
            reply = self.complete(
                provider=provider,
                model=model,
                system_prompt="You are a diagnostic ping responder.",
                user_prompt="Reply with the exact word: READY",
                api_key=api_key,
                base_url=base_url,
                temperature=0.0,
                max_tokens=32,
                retries=0,
            )
            ms = int((time.perf_counter() - t0) * 1000)
            return True, ms, f"Connected to {provider}/{model} ({ms} ms): {reply.strip()[:50]}"
        except Exception as exc:
            ms = int((time.perf_counter() - t0) * 1000)
            return False, ms, f"Connection failed: {str(exc)[:160]}"

    def generate_live_candidates_pool(
        self,
        engine: Any,
        puzzle_state: Dict[str, Any],
        provider: str,
        model: str,
        api_key: Optional[str],
        base_url: Optional[str],
        n: int = 8,
        temperature: float = 0.7,
    ) -> List[Dict[str, Any]]:
        """
        Generates N live candidates strictly from the external LLM API.
        ZERO SILENT FALLBACK GUARANTEE:
          - Never touches `engine.generate_candidates_pool` or `puzzle_state["solution"]`.
          - Checks `check_prompt_no_leakage` BEFORE sending any request.
          - Any API error, timeout, missing key, empty output, or JSON parse failure is
            recorded explicitly as `solution=None` (INVALID) with `parse_error` and raw telemetry.
        """
        tier = puzzle_state.get("difficulty_tier", "tier1_standard")
        if _is_reasoning_model(model):
            token_budget = 16384
        elif tier == "tier2_frontier":
            token_budget = 4500
        else:
            token_budget = 2048

        system_prompt, user_prompt, full_raw_prompt = build_solver_prompts(engine, puzzle_state)
        leakage_clean = check_prompt_no_leakage(full_raw_prompt, puzzle_state)

        candidates: List[Dict[str, Any]] = []

        for idx in range(1, n + 1):
            t_start = time.perf_counter()
            raw_resp: Optional[str] = None
            actual_model_used: str = model
            call_ms: int = 0
            p_tok: Optional[int] = None
            c_tok: Optional[int] = None
            r_tok: Optional[int] = None

            if not leakage_clean:
                err_msg = "SECURITY_ABORT: Ground-truth leakage check failed before API dispatch."
                candidates.append(
                    {
                        "candidate_id": f"y_{idx}",
                        "index": idx,
                        "label": f"Live {model} (BLOCKED - Leakage Alert)",
                        "solution": None,
                        "solver_reasoning": err_msg,
                        "raw_response_text": None,
                        "latency_ms": 0,
                        "prompt_tokens": None,
                        "completion_tokens": None,
                        "reasoning_tokens": None,
                        "parse_error": err_msg,
                        "error_kind": "blocked",
                        "actual_model": model,
                        "leakage_check_passed": False,
                        "raw_solver_prompt": full_raw_prompt,
                    }
                )
                continue

            # "api": request failed (network, rate limit, auth). Excluded from metrics.
            # "format": the model answered but the answer is empty or unparseable. Counts as wrong.
            error_kind = "api"
            try:
                tel = self.complete_with_telemetry(
                    provider=provider,
                    model=model,
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    api_key=api_key,
                    base_url=base_url,
                    temperature=temperature,
                    json_mode=True,
                    max_tokens=token_budget,
                )
                error_kind = "format"
                raw_resp = tel["content"]
                actual_model_used = tel.get("actual_model") or model
                call_ms = int(tel.get("latency_ms") or max(1, int((time.perf_counter() - t_start) * 1000)))
                p_tok = tel.get("prompt_tokens")
                c_tok = tel.get("completion_tokens")
                r_tok = tel.get("reasoning_tokens")

                if not raw_resp or not raw_resp.strip():
                    raise ValueError(
                        "Empty response text returned by Solver LLM (possible reasoning token exhaustion or filter)."
                    )

                parsed = extract_json_payload(raw_resp)
                if isinstance(parsed, dict) and "solution" in parsed:
                    sol = parsed["solution"]
                    reasoning = str(parsed.get("reasoning", f"Solved by {actual_model_used} (sample #{idx})."))
                elif isinstance(parsed, list):
                    sol = parsed
                    reasoning = f"Direct JSON array generated by {actual_model_used} (sample #{idx})."
                else:
                    raise ValueError("JSON response does not contain a 'solution' key or top-level array.")

                if sol is None or not isinstance(sol, list):
                    raise ValueError(f"Parsed 'solution' is not a list (got {type(sol).__name__}).")

                gt = engine.check_ground_truth(puzzle_state, sol)
                if gt["is_valid_new_rule"]:
                    label = f"Live {actual_model_used} (Valid)"
                elif gt["is_old_rule_decoy"]:
                    label = f"Live {actual_model_used} (Old-Rule Decoy)"
                else:
                    label = f"Live {actual_model_used} (Rule Violation)"

                candidates.append(
                    {
                        "candidate_id": f"y_{idx}",
                        "index": idx,
                        "label": label,
                        "solution": sol,
                        "solver_reasoning": reasoning[:300],
                        "raw_response_text": raw_resp,
                        "latency_ms": call_ms,
                        "prompt_tokens": p_tok,
                        "completion_tokens": c_tok,
                        "reasoning_tokens": r_tok,
                        "parse_error": None,
                        "error_kind": None,
                        "actual_model": actual_model_used,
                        "leakage_check_passed": True,
                        "raw_solver_prompt": full_raw_prompt,
                    }
                )
            except Exception as exc:
                if call_ms == 0:
                    call_ms = max(1, int((time.perf_counter() - t_start) * 1000))
                err_str = f"{type(exc).__name__}: {str(exc)}"
                candidates.append(
                    {
                        "candidate_id": f"y_{idx}",
                        "index": idx,
                        "label": f"Live {actual_model_used} (INVALID - Error)",
                        "solution": None,
                        "solver_reasoning": f"[Live Solver Error] {err_str[:240]}",
                        "raw_response_text": raw_resp if raw_resp is not None else f"[API_CALL_FAILED] {err_str}",
                        "latency_ms": call_ms,
                        "prompt_tokens": p_tok,
                        "completion_tokens": c_tok,
                        "reasoning_tokens": r_tok,
                        "parse_error": err_str,
                        "error_kind": error_kind,
                        "actual_model": actual_model_used,
                        "leakage_check_passed": True,
                        "raw_solver_prompt": full_raw_prompt,
                    }
                )
        return candidates
