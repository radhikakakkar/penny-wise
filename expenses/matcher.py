from .parsers import Txn
from .shortcut_log import LogEntry


def match(txns: list[Txn], entries: list[LogEntry], max_days: int = 2):
    """Pair each statement row with the closest-dated log entry (same card, direction and amount)."""
    pairs, used = {}, set()
    for i, t in enumerate(txns):
        candidates = [(abs((e.date - t.date).days), j) for j, e in enumerate(entries)
                      if j not in used and (e.source, e.direction) == (t.source, t.direction)
                      and abs(e.amount - t.amount) < 0.01]
        candidates = [c for c in candidates if c[0] <= max_days]
        if candidates:
            j = min(candidates)[1]
            used.add(j)
            pairs[i] = entries[j]
    leftovers = [e for j, e in enumerate(entries) if j not in used]
    return pairs, leftovers
