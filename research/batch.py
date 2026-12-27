"""Bounded replay. Preserve input order, avoid duplicate deliveries and honor cancellation."""

from concurrent.futures import FIRST_COMPLETED, CancelledError, ThreadPoolExecutor, wait
from threading import Event


def replay_batch(cases, run, workers=4, cancel=None):
    if workers < 1 or workers > 32:
        raise ValueError("workers must be between 1 and 32")
    signal = cancel or Event()
    order = {}
    for item in cases:
        if item.key in order and order[item.key] != item:
            raise ValueError("Idempotency key reused with different input")
        order[item.key] = item
    pending = {}
    results = {}
    queue = iter(order.values())
    with ThreadPoolExecutor(max_workers=workers) as pool:
        try:
            while True:
                if signal.is_set():
                    raise CancelledError()
                while len(pending) < workers:
                    item = next(queue, None)
                    if item is None:
                        break
                    pending[pool.submit(run, item)] = item.key
                if not pending:
                    break
                done, _ = wait(pending, timeout=0.1, return_when=FIRST_COMPLETED)
                for task in done:
                    results[pending.pop(task)] = task.result()
        finally:
            for task in pending:
                task.cancel()
    return {k: results[k] for k in order}
