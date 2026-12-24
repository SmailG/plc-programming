"""Graph rules for the LOGO! circuit spec checker: block feedback loops and flags that nothing writes.

Both are pure functions over plain lists and dicts; logo.py turns a parsed spec into their input.
"""

from __future__ import annotations

from typing import Iterable


def feedback_groups(edges: dict[int, list[int]]) -> list[list[int]]:
    """Groups of block numbers that feed each other, or one block that feeds itself.

    `edges[n]` lists the blocks whose outputs are inputs of block n; targets that are not keys
    (undefined blocks) are ignored. Iterative Tarjan: a recursive walk dies on a long chain.
    """
    index: dict[int, int] = {}
    low: dict[int, int] = {}
    on_stack: set[int] = set()
    stack: list[int] = []
    groups: list[list[int]] = []
    for root in edges:
        if root in index:
            continue
        index[root] = low[root] = len(index)
        stack.append(root)
        on_stack.add(root)
        work = [(root, iter(edges[root]))]
        while work:
            node, children = work[-1]
            descended = False
            for child in children:
                if child not in edges:
                    continue
                if child not in index:
                    index[child] = low[child] = len(index)
                    stack.append(child)
                    on_stack.add(child)
                    work.append((child, iter(edges[child])))
                    descended = True
                    break
                if child in on_stack:
                    low[node] = min(low[node], index[child])
            if descended:
                continue
            work.pop()
            if work:
                low[work[-1][0]] = min(low[work[-1][0]], low[node])
            if low[node] == index[node]:
                group = []
                while True:
                    member = stack.pop()
                    on_stack.discard(member)
                    group.append(member)
                    if member == node:
                        break
                if len(group) > 1 or node in edges[node]:
                    groups.append(sorted(group))
    return groups


def unwritten_reads(reads: Iterable[tuple[int, str]], written: set[str], exempt: set[str]) -> list[tuple[int, str]]:
    """The first read of each flag key (for example `M3`) that no line writes and the device does not drive itself."""
    seen: set[str] = set()
    found: list[tuple[int, str]] = []
    for line, key in reads:
        if key in written or key in exempt or key in seen:
            continue
        seen.add(key)
        found.append((line, key))
    return found
