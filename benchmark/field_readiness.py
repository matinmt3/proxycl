"""Advisory release evidence. Never change ranking, installation or release state."""

from collections import Counter, defaultdict

from benchmark import field

MIN_NETWORKS = 2
MIN_NOVICES = 10
TARGETS = {1: 0.90, 3: 0.95}
DEFAULT_POLICY = "v1"


def _eligible_context(row, build):
    return (
        row["environment"] == "physical"
        and row["tool_build"] == build
        and all(row[key] != "unknown" for key in ("android", "telegram", "termux"))
    )


def _case_summary(contexts):
    """Keep a failed device visible even when another phone passes."""
    cases = {}
    for name in field.CASES:
        if name == "novice-first-connection":
            continue  # A single matrix checkbox cannot stand for ten people.
        latest = Counter(c["cases"][name] for c in contexts)
        cases[name] = "fail" if latest["fail"] else "pass" if latest["pass"] else "pending"
    return cases


def _distinct_networks(entries):
    """Treat aliases or profiles connected by reuse as one path, conservatively."""
    groups = []
    for alias, profile_hash in entries:
        # An alias and a profile digest use disjoint formats. Only count
        # groups here, never return private profile hashes in the report.
        current = {alias, profile_hash}
        separate = []
        for group in groups:
            if current.isdisjoint(group):
                separate.append(group)
            else:
                current.update(group)
        groups = [*separate, current]
    return len(groups)


def _window(row, minutes):
    window = row["windows"][minutes]
    # These are conservative observed rates, not confidence limits.
    measures = window["arms"]["candidate"]
    paired = window["paired_top1"]
    interval = paired["day_cluster_bootstrap_95_pp"]
    missing = []
    if interval is None or interval[0] < 0:
        missing.append("top1_non_regression_unconfirmed")
    for depth, target in TARGETS.items():
        if measures[depth]["success_bounds"][0] < target:
            missing.append(f"observed_top{depth}_below_target")
    return {
        "paired_top1": paired,
        "candidate_top10_slots": window["top10_slots"]["candidate"],
        "candidate": {
            n: {
                "observed": m["observed_successes"],
                "total": m["all_pairs"],
                "unresolved": m["unresolved"],
                "success_bounds": m["success_bounds"],
            }
            for n, m in measures.items()
        },
        "missing": missing,
    }


def _stratum(row):
    paired = row["paired_top1_all_required"]
    windows = {m: _window(row, m) for m in field.REQUIRED_WINDOWS}
    missing = []
    if paired["resolved_pairs"] < field.MIN_PAIRS:
        missing.append("more_complete_pairs")
    if paired["independent_days"] < field.MIN_DAYS:
        missing.append("more_utc_days")
    missing.extend(f"{m}m:{reason}" for m, window in windows.items() for reason in window["missing"])
    return {
        "context": row["context"],
        "device": row["device"],
        "network": row["network"],
        "mode": row["mode"],
        "build_and_policy": row["build_and_policy"],
        "sealed_pairs": row["pairs"],
        "paired_top1_all_required": paired,
        "additional_pairs_needed": max(0, field.MIN_PAIRS - paired["resolved_pairs"]),
        "additional_days_needed": max(0, field.MIN_DAYS - paired["independent_days"]),
        "windows": windows,
        "missing": missing,
    }


def readiness(db, *, build=None):
    """Summarize only the named build. No combining networks, builds, arms or pilots."""
    if build is None:
        from version import __version__

        build = __version__
    if not field.BUILD_PATTERN.fullmatch(build):
        raise ValueError("Use a release version or a full Git commit")
    contexts = {row["id"]: row for row in field.matrix(db)["contexts"] if _eligible_context(row, build)}
    cases = _case_summary(contexts.values())
    novices = Counter(
        status for context, status in db.execute("SELECT context,status FROM novices") if context in contexts
    )
    observations = field.report(db)
    pilot_pairs = 0
    exclusions = Counter()
    strata = []
    networks = defaultdict(set)
    for row in observations["strata"]:
        baseline = row["build_and_policy"]["baseline"]
        candidate = row["build_and_policy"]["candidate"]
        if row["context"] not in contexts:
            exclusions["other_build_nonphysical_or_unknown_versions"] += row["pairs"]
        elif candidate != (build, DEFAULT_POLICY) or candidate == baseline:
            exclusions["other_candidate_policy_or_identical_comparator"] += row["pairs"]
        elif row["mode"] not in ("mtproto", "telegram"):
            exclusions["separate_protocol"] += row["pairs"]
        elif row["cohort"] == "pilot":
            pilot_pairs += row["paired_top1_all_required"]["resolved_pairs"]
        else:
            item = _stratum(row)
            strata.append(item)
            key = (row["mode"], baseline)
            if not item["missing"]:
                profile_hash = field.context_data(db, row["context"])["profile_hash"]
                networks[key].add((row["network"], profile_hash))

    max_networks = max((_distinct_networks(values) for values in networks.values()), default=0)
    missing = []
    if not contexts:
        missing.append("physical_device_with_known_versions")
    if not pilot_pairs:
        missing.append("completed_pilot")
    if max_networks < MIN_NETWORKS:
        missing.append("independent_evaluation_on_two_networks_same_mode_and_baseline")
    if any(item["missing"] for item in strata):
        missing.append("evaluation_strata_with_outstanding_checks")
    if novices.total() < MIN_NOVICES:
        missing.append("ten_distinct_novice_trials")
    if novices["fail"]:
        missing.append("review_failed_first_connections")
    missing.extend("case:" + name for name, status in cases.items() if status != "pass")
    return {
        "build": build,
        "default_ranking_policy": DEFAULT_POLICY,
        "status": "needs_evidence" if missing else "independent_review_required",
        "stable_eligible": False,
        "automatic_promotion": False,
        "thresholds": {
            "resolved_pairs_per_stratum": field.MIN_PAIRS,
            "utc_days_per_stratum": field.MIN_DAYS,
            "required_windows_minutes": list(field.REQUIRED_WINDOWS),
            "optional_window_minutes": 120,
            "distinct_networks": MIN_NETWORKS,
            "candidate_observed_success_targets": TARGETS,
            "novice_trials": MIN_NOVICES,
        },
        "physical_contexts": len(contexts),
        "cases": cases,
        "novices": {"pass": novices["pass"], "fail": novices["fail"], "observed": novices.total()},
        "pilot_complete_pairs": pilot_pairs,
        "evaluation_strata": strata,
        "excluded_pairs": dict(exclusions),
        "largest_matching_network_count": max_networks,
        "missing": missing,
        "manual_checks": [
            "Verify independent participants, networks, client builds, pilot and predeclared study design.",
            "Review raw evidence, uncertainty and failures. Success bounds reflect unknown outcomes only.",
            "Check the separate protocol calibration before any policy change, including top ten quality.",
            "Verify automated suites, release ZIP, public install, SHA-256, privacy and rollback.",
        ],
    }
