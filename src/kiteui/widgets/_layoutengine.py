"""Integer allocation of space along one layout axis."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ItemSpec:
    """One non-empty item's bounds, preference, and resizing capabilities."""

    minimum: int
    hint: int
    maximum: int
    stretch: int = 0
    grow: bool = True
    expand: bool = False
    shrink: bool = True


def _weighted_sizes(total, indices, weights, lower, upper):
    """Allocate a weighted total with inclusive per-item bounds."""
    result = {}
    pending = list(indices)
    while pending:
        weight_sum = sum(weights[i] for i in pending)
        products = {i: total * weights[i] for i in pending}
        below = [i for i in pending if products[i] < lower[i] * weight_sum]
        above = [i for i in pending if products[i] > upper[i] * weight_sum]
        # Clipping at both ends can pull the ratio in either direction.
        # Freeze only the bounds that remain binding as the ratio moves.
        clipped = (
            sum(lower[i] * weight_sum - products[i] for i in below)
            - sum(products[i] - upper[i] * weight_sum for i in above)
        )
        if not clipped:
            result.update(
                (i, min(upper[i], max(lower[i], products[i] // weight_sum)))
                for i in pending
            )
            remainder = total - sum(result[i] for i in pending)
            for i in pending:
                if remainder and products[i] % weight_sum and (
                    lower[i] * weight_sum < products[i] < upper[i] * weight_sum
                ):
                    result[i] += 1
                    remainder -= 1
            break
        bound, fixed = (lower, below) if clipped > 0 else (upper, above)
        fixed = set(fixed)
        for i in fixed:
            result[i] = bound[i]
            total -= bound[i]
        pending = [i for i in pending if i not in fixed]
    return result


def distribute(items: list[ItemSpec], space: int, spacing: int) -> list[tuple[int, int]]:
    """Return integer (position, size) pairs in input order.

    Space includes gaps. Under pressure, shrinkable items give up space in
    proportion to their flexibility. With stretch, the available total for
    stretched items is shared by weight with hints as lower bounds. Otherwise,
    expanding or growing items share extra space above their hints.
    """
    if not items:
        return []
    available = space - (len(items) - 1) * spacing
    minimums = [item.minimum for item in items]
    sizes = [item.hint for item in items]
    hint_sum = sum(sizes)
    if available <= sum(minimums):
        sizes = minimums
    elif available < hint_sum:
        capacity = [item.hint - item.minimum if item.shrink else 0 for item in items]
        eligible = [i for i, cap in enumerate(capacity) if cap]
        reductions = _weighted_sizes(
            min(hint_sum - available, sum(capacity)),
            eligible, capacity, [0] * len(items), capacity,
        )
        for i, reduction in reductions.items():
            sizes[i] -= reduction
    elif available > hint_sum:
        _grow(items, sizes, available - hint_sum)
    position = 0
    result = []
    for size in sizes:
        result.append((position, size))
        position += size + spacing
    return result


def _grow(items, sizes, extra):
    maximums = [item.maximum for item in items]
    stretches = [item.stretch for item in items]
    weighted = [i for i, item in enumerate(items) if item.stretch > 0]
    if weighted:
        base = sum(sizes[i] for i in weighted)
        amount = min(extra, sum(maximums[i] for i in weighted) - base)
        for i, size in _weighted_sizes(base + amount, weighted, stretches, sizes, maximums).items():
            sizes[i] = size
        extra -= amount

    unit = [1] * len(items)
    zero = [0] * len(items)
    for flag in ("expand", "grow"):
        if not extra:
            break
        capacity = [maximum - size for size, maximum in zip(sizes, maximums)]
        eligible = [i for i, item in enumerate(items) if getattr(item, flag) and capacity[i] > 0]
        amount = min(extra, sum(capacity[i] for i in eligible))
        for i, addition in _weighted_sizes(amount, eligible, unit, zero, capacity).items():
            sizes[i] += addition
        extra -= amount
