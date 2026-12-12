"""
Runs a `verify_solution(state)` function from a code string with a restricted set of builtins.

LLM-written verifiers run in a separate process so an infinite loop or a crash cannot hang the
server or the experiment runner. This module has no project imports on purpose: a spawned child
process only has to import this file.

Note: restricted builtins are not a security sandbox. Only run code from models you chose.
"""
import builtins
import copy
import multiprocessing
from typing import Any, Callable, Dict, List, Optional, Tuple

DEFAULT_TIMEOUT_S = 5.0

_SAFE_BUILTIN_NAMES = (
    "abs", "all", "any", "bool", "dict", "divmod", "enumerate", "filter", "float", "frozenset",
    "int", "isinstance", "iter", "len", "list", "map", "max", "min", "next", "range", "repr",
    "reversed", "round", "set", "sorted", "str", "sum", "tuple", "zip",
    "Exception", "ValueError", "TypeError", "IndexError", "KeyError", "StopIteration",
)


def _safe_builtins() -> Dict[str, Any]:
    return {name: getattr(builtins, name) for name in _SAFE_BUILTIN_NAMES}


# Starting a Python process can take seconds on Windows; this limit only covers startup and
# defining the function. The per-candidate `timeout_s` only covers running verify_solution.
STARTUP_TIMEOUT_S = 60.0


def _error(message: str) -> Dict[str, Any]:
    return {"passed": False, "violations": [message], "execution_error": message}


def _load_function(code_str: str) -> Tuple[Optional[Callable], Optional[str]]:
    namespace: Dict[str, Any] = {"__builtins__": _safe_builtins()}
    try:
        exec(code_str, namespace, namespace)
    except Exception as exc:
        return None, f"{type(exc).__name__}: {exc}"
    fn = namespace.get("verify_solution")
    if not callable(fn):
        return None, "Missing verify_solution function"
    return fn, None


def _call(fn: Callable, candidate_solution: Any, puzzle: Any = None) -> Dict[str, Any]:
    try:
        # A fresh copy of the puzzle data per call, so the code cannot carry state between candidates.
        out = fn(candidate_solution) if puzzle is None else fn(candidate_solution, copy.deepcopy(puzzle))
        if isinstance(out, tuple) and len(out) == 2:
            passed, violations = out
        else:
            passed, violations = out, []
        return {
            "passed": bool(passed),
            "violations": [str(v) for v in (violations or [])],
            "execution_error": None,
        }
    except Exception as exc:
        return _error(f"{type(exc).__name__}: {exc}")


def run_verifier_inline(code_str: str, candidate_solution: Any, puzzle: Any = None) -> Dict[str, Any]:
    fn, load_error = _load_function(code_str)
    if load_error:
        return _error(load_error)
    return _call(fn, candidate_solution, puzzle)


def _batch_worker(code_str: str, conn: Any, puzzle: Any = None) -> None:
    fn, load_error = _load_function(code_str)
    try:
        conn.send(("ready", load_error))
        while True:
            command, solution = conn.recv()
            if command == "stop":
                break
            try:
                conn.send(_call(fn, solution, puzzle))
            except (EOFError, OSError):
                raise
            except Exception as exc:  # result not picklable
                conn.send(_error(f"Sandbox worker error: {type(exc).__name__}: {exc}"))
    except (EOFError, OSError):
        pass  # the parent closed the pipe (load error, timeout or done); exit quietly
    finally:
        conn.close()


def _stop(proc: Any, conn: Any) -> None:
    conn.close()
    proc.join(0.5)
    if proc.is_alive():
        proc.terminate()
        proc.join()


def run_verifier_batch_isolated(
    code_str: str, solutions: List[Any], timeout_s: float = DEFAULT_TIMEOUT_S, puzzle: Any = None
) -> List[Dict[str, Any]]:
    """
    Runs verify_solution on each solution in one child process. If `puzzle` is given, the code is
    called as verify_solution(solution, puzzle). If a call times out or crashes,
    that candidate is marked as failed and a fresh process continues with the rest.
    """
    ctx = multiprocessing.get_context("spawn")
    results: List[Dict[str, Any]] = []
    while len(results) < len(solutions):
        conn, child_conn = ctx.Pipe(duplex=True)
        worker_args = (code_str, child_conn) if puzzle is None else (code_str, child_conn, puzzle)
        proc = ctx.Process(target=_batch_worker, args=worker_args, daemon=True)
        proc.start()
        child_conn.close()
        try:
            if not conn.poll(STARTUP_TIMEOUT_S):
                msg = f"Verifier code did not load within {STARTUP_TIMEOUT_S:.0f}s"
                results.extend(_error(msg) for _ in range(len(solutions) - len(results)))
                break
            _, load_error = conn.recv()
            if load_error:
                results.extend(_error(load_error) for _ in range(len(solutions) - len(results)))
                break
            while len(results) < len(solutions):
                conn.send(("run", solutions[len(results)]))
                if not conn.poll(timeout_s):
                    results.append(_error(f"Timeout after {timeout_s:.1f}s"))
                    break  # restart a clean process for the remaining candidates
                results.append(conn.recv())
            else:
                conn.send(("stop", None))
        except (EOFError, OSError):
            results.append(_error("Sandbox process crashed"))
        finally:
            _stop(proc, conn)
    return results
