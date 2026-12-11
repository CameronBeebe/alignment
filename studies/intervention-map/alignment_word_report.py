"""Render the validated weighted estimates without changing any labels."""


def ratio_text(stats):
    if stats["ratio"] is None:
        return "not estimable because at least one weighted total is zero"
    low, high = stats["ci95"]
    return f'{stats["ratio"]:.2f} (95% interval {low:.2f}–{high:.2f})'


def share_text(stats):
    if stats["share"] is None:
        return "undefined | —"
    bounds = stats["ci95"]
    interval = f"{bounds[0]:.1%}–{bounds[1]:.1%}" if bounds else "—"
    return f'{stats["share"]:.1%} | {interval}'


def render(summary):
    domain = "substantive_and_self_framed"
    primary = summary[domain]
    strata = primary["positive_by_stratum"]
    ratio = primary["weight_to_runtime"]
    excluded = summary["excluding_pilot"][domain]
    interval = ratio["ci95"]
    if interval is None:
        conclusion = "The data do not support an interval estimate of the ratio."
    elif interval[0] <= 1 <= interval[1]:
        conclusion = "The sampling interval includes equal emphasis."
    elif interval[1] < 1:
        conclusion = "The sampling interval favors runtime supervision."
    else:
        conclusion = "The sampling interval favors changes to model parameters."
    lines = [
        "# What do self-described AI alignment papers study?",
        "",
        f"The estimated parameter-to-runtime ratio is **{ratio_text(ratio)}**. {conclusion}",
        "",
        f'Jev evaluated {summary["papers"]} papers covering {summary["pages"]:,} pages. '
        f'Of these, {primary["sampled"]} papers met both criteria for substantive behavioral '
        f"alignment and author framing. The narrow-phrase sample contributed "
        f'{strata["named_phrase"]} of 256 and the other word variants contributed '
        f'{strata["other_variant"]} of 256.',
        "",
        "| Focus among qualifying papers | Papers | Weighted share | 95% sampling interval |",
        "|---|---:|---:|---:|",
    ]
    for label, key in [
        ("Acting model parameters", "weights"),
        ("Runtime supervision", "runtime"),
        ("Parameters only", "weight_only"),
        ("Runtime only", "runtime_only"),
        ("Both", "both"),
        ("Neither", "neither"),
    ]:
        s = primary["focus"][key]
        lines.append(f'| {label} | {s["count"]} | {share_text(s)} |')
    for label, key in [
        ("Graded check for parameters", "parameter_centrality"),
        ("Graded check for runtime", "runtime_centrality"),
    ]:
        s = primary["graded_cross_check"][key]
        lines.append(f'| {label} | {s["count"]} | {share_text(s)} |')
    lines.extend(
        [
            "",
            "The first two rows can overlap. The graded check includes a method when the combined "
            "probability of secondary or main investigation reaches 0.50.",
            "",
            "## Sensitivity",
            "",
            f'Excluding three pilot overlaps leaves {excluded["sampled"]} eligible papers among 509. '
            f'The ratio is {ratio_text(excluded["weight_to_runtime"])}. '
            "This calculation uses the nonpilot population within each stratum.",
            "",
            f"Without the author-framing requirement, the ratio is "
            f'{ratio_text(summary["substantive_alignment"]["weight_to_runtime"])}. '
            f"Counting interventions anywhere in the eligible papers’ contributions gives "
            f'{ratio_text(primary["intervention_ratio"])}.',
            "",
            "## Scope and limitations",
            "",
            "The population covers 47,431 alignment-word matches in seven primary arXiv categories "
            "from November 2021 through October 2026. Each narrow-phrase paper represents 4,133/256 "
            "records and each other variant represents 43,298/256. Estimates use a 0.50 threshold. "
            "Intervals account for stratified sampling and treat Jev labels as fixed. "
            "The revised questions were developed after examining a 64-paper pilot. "
            "Authors may use alignment language for a technical operation unrelated to their own behavioral aims.",
            "",
            f'{summary["pages_under_40_chars"]} extracted pages contained fewer than 40 characters. '
            "Text extraction can omit figures and equations. The [influence table](influence.csv) "
            "shows what changes if any one qualifying paper falls outside the scope.",
        ]
    )
    return "\n".join(lines) + "\n"
