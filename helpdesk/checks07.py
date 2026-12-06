"""Automatic checks for the Lab 07 exercises."""
from __future__ import annotations

import asyncio

import numpy as np

from . import scale as S
from .checks import TODO, _report
from .checks02 import use  # noqa: F401


def check_exercise_1(pods_needed) -> bool:
    if pods_needed(60, 2, 6) is None:
        print(TODO); return False
    cases = [((60, 2, 6), {}, 20), ((60, 2, 6), {"headroom": 0.3}, 26), ((10, 1.5, 4), {}, 4),
             ((100, 0.5, 10), {}, 5), ((1, 1, 8), {}, 1), ((0, 2, 6), {}, 0)]
    results = []
    for args, kw, want in cases:
        got = pods_needed(*args, **kw)
        results.append((got == want, f"pods_needed{args}{' ' + str(kw) if kw else ''} = {got} (expected {want})"))
    return _report(results, "in flight = rate x latency; pods = ceil(in flight x (1 + headroom) / per pod).")


def check_exercise_2(lookup) -> bool:
    m = np.eye(4)
    q = np.array([0.0, 0.96, 0.28, 0.0])
    if lookup(q, m, 0.5) is None and lookup(q, m, 0.1) is None:
        print(TODO); return False
    results = [
        (lookup(q, m, 0.9) == 1, "returns the index of the most similar row when it clears the threshold"),
        (lookup(q, m, 0.97) is None, "returns None when the best match is below the threshold"),
        (lookup(q, m, 0.96) == 1, "a similarity exactly at the threshold counts as a hit"),
        (lookup(q, None, 0.5) is None, "an empty cache (matrix None) returns None"),
        (lookup(q, np.zeros((0, 4)), 0.5) is None, "an empty matrix returns None"),
    ]
    return _report(results, "sims = matrix @ query_vec; best = argmax; compare sims[best] with the threshold.")


def check_exercise_3(route, traffic) -> bool:
    if route("hi") is None:
        print(TODO); return False
    r = S.evaluate_router(route, traffic)
    big = S.evaluate_router(lambda q: S.LARGE, traffic)
    results = [
        (route("How long does a refund take?") == S.SMALL, "a simple policy question goes to the small model"),
        (route("I'm on Standard but I work from home now. Would Green Saver be cheaper for my usage?") == S.LARGE,
         "an unseen personal, multi-part question goes to the large model"),
        (r["share_to_small"] >= 0.5, f"at least half the traffic goes to the small model ({r['share_to_small']:.0%})"),
        (r["quality"] >= big["quality"] - 0.03, f"quality {r['quality']:.0%} is within 3 points of all-large ({big['quality']:.0%})"),
        (r["hard_quality"] >= 0.75, f"hard questions still mostly get good answers ({r['hard_quality']:.0%})"),
    ]
    return _report(results, "long, personal ('my bill'), or multi-part questions need the large model.")


def check_exercise_4(limited_call) -> bool:
    async def run():
        async def ok():
            return "answer"

        async def boom():
            raise RuntimeError("429 overloaded")
        sem = asyncio.Semaphore(1)
        first = await limited_call(sem, ok, 0.05)
        free_after = not sem.locked()
        await sem.acquire()                          # someone else holds the only slot
        t = asyncio.get_running_loop().time()
        shed = await limited_call(sem, ok, 0.05)
        waited = asyncio.get_running_loop().time() - t
        sem.release()
        try:
            await limited_call(sem, boom, 0.05)
            raised = False
        except RuntimeError:
            raised = True
        return first, free_after, shed, waited, raised, not sem.locked()
    try:
        out = _run(run())
    except Exception as e:
        out = None
        print(f"  (raised {type(e).__name__}: {e})")
    if out is None or out[0] is None:
        print(TODO); return False
    first, free_after, shed, waited, raised, free_after_error = out
    results = [
        (first == "answer", "with a free slot, returns the call's result"),
        (free_after, "releases the slot afterwards"),
        (shed == "shed", f"with no free slot, returns 'shed' (got {shed!r})"),
        (0.03 <= waited < 0.5, f"...after waiting about max_wait ({waited:.2f}s for 0.05s)"),
        (raised and free_after_error, "if the call raises, the error comes through AND the slot is released"),
    ]
    return _report(results, "asyncio.wait_for(sem.acquire(), timeout=max_wait); then try: await call() finally: sem.release().")


def _run(coro):
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    import concurrent.futures                        # inside Jupyter's loop: run in a helper thread
    with concurrent.futures.ThreadPoolExecutor(1) as ex:
        return ex.submit(asyncio.run, coro).result()


def check_exercise_5(pick_threshold, pairs, embedder, traffic) -> bool:
    t = pick_threshold(pairs)
    if t is None:
        print(TODO); return False
    wrong_max = pairs[~pairs.same].similarity.max()
    results = [(wrong_max < t <= wrong_max + 0.05, f"threshold {t} is just above the most similar different-meaning pair ({wrong_max:.3f})")]
    rep = S.replay(S.SemanticCache(embedder, t), traffic)
    results.append(((rep.outcome == "WRONG hit").sum() == 0, "replaying the traffic serves no wrong answers"))
    results.append(((rep.outcome == "hit").sum() > 0, f"and still saves some calls ({(rep.outcome == 'hit').sum()} hits)"))
    return _report(results, "look at the pairs that are NOT the same; the threshold must sit above all of them.")
