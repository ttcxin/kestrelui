"""Exhaust the small integer allocation boundaries and test larger examples."""

from fractions import Fraction
from itertools import product

import pytest

from kestrelui.widgets._layoutengine import ItemSpec, distribute


def _sizes(items, space, spacing=0):
    return [size for _, size in distribute(items, space, spacing)]


@pytest.mark.parametrize("space, stretch, expanding, maximum, expected", [
    (240, (0, 0, 0), (), 500, [80, 80, 80]),
    (400, (0, 0, 0), (), 500, [134, 133, 133]),
    (400, (0, 0, 0), (1,), 500, [100, 200, 100]),
    (400, (1, 2, 1), (), 500, [100, 200, 100]),
    (400, (1, 1, 0), (), 500, [150, 150, 100]),
    (120, (0, 0, 0), (), 500, [50, 50, 50]),
    (400, (0, 0, 0), (0, 1, 2), 110, [110, 145, 145]),
])
def test_acceptance_cases(space, stretch, expanding, maximum, expected):
    items = [ItemSpec(50, 100, maximum if i == 0 else 500, weight, expand=i in expanding)
             for i, weight in enumerate(stretch)]
    assert _sizes(items, space) == expected


@pytest.mark.parametrize("space", range(-2, 14))
@pytest.mark.parametrize("spacing", [0, 1, 3])
def test_fixed_items_and_spacing(space, spacing):
    items = [ItemSpec(n, n, n, grow=False, shrink=False) for n in (1, 2, 3)]
    assert distribute(items, space, spacing) == [(0, 1), (1 + spacing, 2), (3 + 2 * spacing, 3)]


@pytest.mark.parametrize("first", range(1, 6))
@pytest.mark.parametrize("second", range(1, 6))
def test_shrink_all_integer_deficits(first, second):
    items = [ItemSpec(2, 2 + first, 12), ItemSpec(1, 1 + second, 12, expand=True)]
    for deficit in range(first + second + 2):
        available = 3 + first + second - deficit
        if available <= 3:
            expected = [2, 1]
        else:
            share = Fraction(deficit * first, first + second)
            removed_first = share.__ceil__()
            expected = [2 + first - removed_first, 1 + second - deficit + removed_first]
        assert _sizes(items, available) == expected


@pytest.mark.parametrize("first_cap", range(6))
@pytest.mark.parametrize("second_cap", range(6))
def test_equal_growth_all_integer_capacities(first_cap, second_cap):
    items = [ItemSpec(1, 2, 2 + first_cap), ItemSpec(0, 3, 3 + second_cap)]
    for extra in range(first_cap + second_cap + 2):
        used = min(extra, first_cap + second_cap)
        first = max(used - second_cap, min(first_cap, (used + 1) // 2))
        expected = [2 + first, 3 + used - first]
        assert _sizes(items, 5 + extra) == expected


@pytest.mark.parametrize("first_weight, second_weight", tuple(product(range(1, 5), repeat=2)))
@pytest.mark.parametrize("third_weight", [1, 3, 6])
def test_weighted_bounds_in_both_directions(first_weight, second_weight, third_weight):
    # Enumerate all breakpoints of the clamped weighted-size function.
    bounds = [(3, 5), (0, 9), (1, 4)]
    weights = [first_weight, second_weight, third_weight]
    items = [ItemSpec(hint, hint, upper, weight) for (hint, upper), weight in zip(bounds, weights)]
    ratios = sorted({Fraction(value, weight)
                     for (hint, upper), weight in zip(bounds, weights) for value in (hint, upper)})

    def shares(ratio):
        return [min(upper, max(hint, ratio * weight))
                for (hint, upper), weight in zip(bounds, weights)]

    for space in range(sum(hint for hint, _ in bounds), sum(upper for _, upper in bounds) + 2):
        total = min(space, sum(upper for _, upper in bounds))
        for left, right in zip(ratios, ratios[1:]):
            lower, upper = sum(shares(left)), sum(shares(right))
            if lower <= total <= upper:
                ratio = left if total == lower else left + (right - left) * Fraction(total - lower, upper - lower)
                break
        ideal = shares(ratio)
        expected = [int(value) for value in ideal]
        fractional = [i for i, value in enumerate(ideal) if value != int(value)]
        for index in fractional[:total - sum(expected)]:
            expected[index] += 1
        assert _sizes(items, space) == expected


def test_empty_distribution():
    assert distribute([], 17, 4) == []


def test_nonshrinkable_items_keep_preferences_between_minimum_and_hints():
    items = [ItemSpec(0, 5, 8, shrink=False), ItemSpec(1, 3, 5)]
    assert _sizes(items, 3) == [5, 1]
    assert _sizes(items, 1) == [0, 1]


def test_stretch_precedes_expanding_and_cannot_cross_hint_floor():
    items = [ItemSpec(1, 5, 40, 1), ItemSpec(1, 2, 40, 10), ItemSpec(1, 3, 40, expand=True)]
    assert _sizes(items, 13) == [5, 5, 3]


def test_remainder_goes_to_first_fractional_item():
    items = [ItemSpec(0, 0, 8, 2), ItemSpec(0, 0, 8, 1), ItemSpec(0, 0, 8, 1)]
    assert _sizes(items, 2) == [1, 1, 0]


def test_capped_stretch_and_expanding_items_pass_surplus_to_other_growing_items():
    items = [ItemSpec(0, 5, 6, 1), ItemSpec(0, 5, 8, expand=True), ItemSpec(0, 5, 30)]
    assert _sizes(items, 18) == [6, 7, 5]
    assert _sizes(items, 22) == [6, 8, 8]
