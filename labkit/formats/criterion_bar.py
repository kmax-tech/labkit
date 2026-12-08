"""criterion_bar — [criterion-1]'s bar in the estimator and prompt skeletons.

    criterion_bar.require_form_if_registered(cfg.bar_criterion, cfg.at_least, cfg.margin)   # MeasureConfig.__post_init__
    bar = criterion_bar.bar_of(cfg.at_least, cfg.margin, null_value)   # evaluate_rows
    passed = score >= bar

[criterion-1], where registered (an offer in exploration, owed in
confirmation), registers exactly one of two constants (LAB-035 Thresholds
belong to the run, not to the measure; docs/notes/2026-11-02-absolute-task-bar.md):
`at_least`, a bar the task states, is the bar as written whatever the null
lane scores; `margin` is a lead over the null value the skeleton computes
(the estimator's permutation expectation or refit mean, the prompt
skeleton's null-lane accuracy). The one home of the two forms, their
refusal and the arithmetic, so the two skeletons cannot drift apart — and
of the accuracy against permuted gold both compute
(`permuted_gold_accuracy`). A
registered value is read as written (`Fraction(str(value))`, 0.25 = 1/4):
in floats a lane exactly at the bar would fail by one ulp. Pure: nothing here
reads or writes a file.
"""  # noqa: E501 the two call lines as written

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from fractions import Fraction

#: the two constants, by their names in the [[promise]] table
AT_LEAST = "at_least"
MARGIN = "margin"


def require_one_form(at_least: float | None, margin: float | None) -> None:
    """Return when exactly one of AT_LEAST and MARGIN is registered (not
    None). Raises ValueError naming both forms otherwise — both would leave
    the verdict to whichever the code reads, neither registers no bar."""
    if (at_least is None) != (margin is None):
        return
    given = (
        f"both `{AT_LEAST}` and `{MARGIN}`"
        if margin is not None
        else f"neither `{AT_LEAST}` nor `{MARGIN}`"
    )
    raise ValueError(
        f"[criterion-1] registers {given} — register one in its constants: "
        f"`{AT_LEAST} = <value>` for a bar the task states (absolute; name its "
        f"source in the sentence), or `{MARGIN} = <value>` for a lead over the "
        "null value"
    )


def require_form_if_registered(
    registered: bool, at_least: float | None, margin: float | None
) -> None:
    """Return when the bar's constants fit whether [criterion-1] is
    REGISTERED: registered, exactly one of AT_LEAST and MARGIN
    (`require_one_form`); not registered — the criterion offered, not taken
    — neither. Raises ValueError naming the form otherwise: a constant
    without its criterion is a bar nothing judges."""
    if registered:
        require_one_form(at_least, margin)
        return
    given = [n for n, v in ((AT_LEAST, at_least), (MARGIN, margin)) if v is not None]
    if given:
        raise ValueError(
            f"`{'` and `'.join(given)}` registered without [criterion-1] — a bar "
            "nothing judges: register the criterion's table, or drop the constant"
        )


def bar_of(
    at_least: float | None, margin: float | None, null_value: Fraction | float
) -> Fraction | float:
    """[criterion-1]'s bar: AT_LEAST as written, or NULL_VALUE plus MARGIN as
    written — a Fraction where NULL_VALUE is one, a float where it is a float
    (r2, spearman). Raises ValueError unless exactly one form is registered
    (`require_one_form`)."""
    require_one_form(at_least, margin)
    if at_least is not None:
        return Fraction(str(at_least))
    assert margin is not None  # require_one_form said so
    return null_value + Fraction(str(margin))


def permuted_gold_accuracy(
    predictions: Sequence[object], golds: Sequence[object]
) -> Fraction:
    """The accuracy PREDICTIONS reach, on average, against their GOLDS
    permuted uniformly — exact, no draw: each item's permuted label is
    distributed as the gold, so it is the sum over the gold labels of (the
    share of predictions that are that label) · (the share of items with
    that gold). A missing prediction (None) is never correct. A constant
    prediction gives the gold share of its class, any predictions on
    balanced two-label gold 1/2. The null value of an accuracy in both
    skeletons: the estimator's `permutation_expectation`, the prompt
    skeleton's chance count (`_expected_correct`, this times the items).
    Raises ValueError without items or when the two differ in length."""
    n = len(golds)
    if n == 0:
        raise ValueError("permuted_gold_accuracy(): no labelled items")
    if len(predictions) != n:
        raise ValueError(
            f"permuted_gold_accuracy(): {len(predictions)} predictions for {n} "
            "gold labels — one prediction per item, None for a missing one"
        )
    predicted = Counter(p for p in predictions if p is not None)
    return sum(
        (Fraction(predicted[g], n) * Fraction(k, n) for g, k in Counter(golds).items()),
        Fraction(0),
    )
