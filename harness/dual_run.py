"""CLI for separate per-reader editing, validation, then frozen evaluation."""

import argparse
from concurrent.futures import ThreadPoolExecutor

from .core import MODELS, check
from .dual_io import HOME, SEED, STAGES, batch, frozen, lock
from .dual_policy import ROUNDS, guard, reads, revision, select


def run(live=False, workers=8, until="test"):
    policies = {m: {(s, 0): SEED[s] for s in STAGES} for m in MODELS}
    for i in (0, *ROUNDS):
        if i:
            with ThreadPoolExecutor(max_workers=min(workers, len(MODELS))) as pool:
                jobs = {m: pool.submit(revision, m, policies[m], i, live) for m in MODELS}
                for m, job in jobs.items():
                    revised = job.result()
                    policies[m].update({(s, i): revised[s] for s in STAGES})
        print("development", i, flush=True)
        batch("dev", [(m, s, i, policies[m][s, i]) for m in MODELS for s in STAGES], workers, live)
    winners = {m: select(reads("dev", m, policies[m])) for m in MODELS}
    frozen(HOME / "choices.json", winners, live)
    limited = {
        m: {(s, i): policies[m][s, i] for s in STAGES for i in (0, winners[m][s])} for m in MODELS
    }
    frozen(
        HOME / "policies.json",
        {m: {f"{s}-{i}": p for (s, i), p in d.items()} for m, d in policies.items()},
        live,
    )
    if until == "dev":
        return
    specs = [(m, s, i, p) for m in MODELS for (s, i), p in limited[m].items()]
    batch("validation", specs, workers, live)
    checks = {}
    for m in MODELS:
        get = reads("validation", m, limited[m])
        checks[m] = guard(get(0, 0), get(winners[m]["vision"], winners[m]["check"]))
    frozen(HOME / "validation.json", checks, live)
    if until == "validation":
        return
    batch("test", specs, workers, live)
    check(not list(HOME.rglob("*.pending")), "unresolved request")
    for key, count in (("readers", 1152), ("editors", 6), ("plans", 32)):
        check(len(list((HOME / key).glob("*/*.json"))) == count, key + " count")
    return winners, checks, limited


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--send-to-codex", action="store_true")
    p.add_argument("--verify", action="store_true")
    p.add_argument("--until", choices=["dev", "validation", "test"], default="test")
    p.add_argument("--workers", type=int, choices=range(1, 9), default=8)
    args = p.parse_args()
    if args.send_to_codex:
        check(not args.verify, "verify mode is offline")
        with lock():
            run(True, args.workers, args.until)
    elif args.verify:
        run(False, args.workers, args.until)
    else:
        print("Offline status. No submissions.")
        for m in MODELS:
            print(m, {k: len(list((HOME / k / m).glob("*.json"))) for k in ("readers", "editors")})
        print("unresolved", len(list(HOME.rglob("*.pending"))))


if __name__ == "__main__":
    main()
