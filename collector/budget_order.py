"""Schedule budgeted feeds without changing catalog order or attribution."""

import asyncio
from collections import deque

from utils.data_budget import FeedBudgetLimit, current_budget


def _indices(sources, history):
    local = [i for i, source in enumerate(sources) if source.url.startswith(("file://", "manual://"))]
    local_set = set(local)
    remote = [i for i in range(len(sources)) if i not in local_set]
    rows = history or [{} for _ in sources]

    def last_visit(i):
        return max(rows[i].get("last_checked") or 0, rows[i].get("budget_attempt_at") or 0)

    def yield_score(i):
        row = rows[i]
        return (row.get("qualified") or 0) / (1 + (row.get("checked") or 0))

    explore = deque(sorted(remote, key=last_visit))
    proven = deque(sorted(remote, key=lambda i: (-yield_score(i), last_visit(i))))
    seen = set()
    yield from local
    # Start with discovery to rotate a list even when one large feed fills the quota.
    while len(seen) < len(remote):
        queue = explore if len(seen) % 4 == 0 else proven
        while queue[0] in seen:
            queue.popleft()
        index = queue.popleft()
        seen.add(index)
        yield index


async def collect_groups(sources, health, fetch, skipped):
    budget = current_budget()
    if budget is None:
        return await asyncio.gather(*(fetch(i) for i in range(len(sources))))

    groups = [None] * len(sources)
    for i in _indices(sources, health.rows(sources)):
        if not sources[i].url.startswith(("file://", "manual://")):
            try:
                budget.check("feed")
            except FeedBudgetLimit:
                groups[i] = skipped(i)
                continue
        groups[i] = await fetch(i)
    return groups
