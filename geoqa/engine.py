"""Run every configured check over a set of layers."""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional

from . import checks
from .model import Issue, Layer
from .rules import severity_for, validate_rules

ProgressFn = Callable[[str], None]


@dataclass
class QAResult:
    rules_name: str
    issues: List[Issue]
    feature_counts: Dict[str, int]
    run_at: str
    seconds: float
    source: str = ""
    layers: Dict[str, Layer] = field(default_factory=dict, repr=False)

    @property
    def errors(self) -> int:
        return sum(1 for i in self.issues if i.severity == "error")

    @property
    def warnings(self) -> int:
        return sum(1 for i in self.issues if i.severity == "warning")

    def summary(self) -> Dict[str, Dict[str, int]]:
        """{layer: {rule: count}}"""
        out: Dict[str, Dict[str, int]] = {}
        for issue in self.issues:
            out.setdefault(issue.layer, {}).setdefault(issue.rule, 0)
            out[issue.layer][issue.rule] += 1
        return out

    def features_with_issues(self, layer: str) -> int:
        return len({i.oid for i in self.issues if i.layer == layer and i.oid is not None})


def run_qa(
    layers: Dict[str, Layer],
    rules: Dict[str, Any],
    source: str = "",
    progress: Optional[ProgressFn] = None,
) -> QAResult:
    validate_rules(rules)
    say = progress or (lambda _msg: None)
    sev = lambda rule: severity_for(rules, rule)  # noqa: E731
    started = time.perf_counter()
    issues: List[Issue] = []
    expected_wkid = rules.get("expected_wkid")

    for name, cfg in rules["layers"].items():
        layer = layers.get(name)
        if layer is None:
            issues.append(Issue(name, None, "missing_layer", sev("missing_layer"),
                                f"Layer '{name}' named in the rules was not found in the source"))
            say(f"{name}: not found")
            continue
        say(f"{name}: checking {len(layer.features)} features")

        want = cfg.get("geometry_type")
        if want and want != layer.geometry_type:
            issues.append(Issue(name, None, "geometry_type", sev("geometry_type"),
                                f"Expected {want} geometry, found {layer.geometry_type}"))
        if expected_wkid is not None and layer.wkid != expected_wkid:
            issues.append(Issue(name, None, "crs", sev("crs"),
                                f"Spatial reference is {layer.wkid}, expected {expected_wkid}"))

        missing = checks.check_fields_exist(layer, cfg, sev)
        issues.extend(missing)
        missing_names = {i.field.lower() for i in missing}

        def keep(fields):
            return [f for f in fields if f.lower() not in missing_names]

        def keep_map(mapping):
            return {k: v for k, v in mapping.items() if k.lower() not in missing_names}

        issues.extend(checks.check_required(layer, keep(cfg.get("required_fields", [])), sev))
        issues.extend(checks.check_unique(layer, keep(cfg.get("unique_fields", [])), sev))
        issues.extend(checks.check_domains(layer, keep_map(cfg.get("domains", {})), sev))
        issues.extend(checks.check_ranges(layer, keep_map(cfg.get("ranges", {})), sev))
        issues.extend(checks.check_patterns(layer, keep_map(cfg.get("patterns", {})), sev))
        issues.extend(checks.check_geometry(layer, cfg.get("geometry", {}), sev))
        if "extent" in cfg:
            issues.extend(checks.check_extent(layer, cfg["extent"], sev))
        for conn in cfg.get("connectivity", []):
            issues.extend(checks.check_connectivity(layer, conn, layers, sev))

    return QAResult(
        rules_name=rules.get("name", "QA run"),
        issues=issues,
        feature_counts={n: len(l.features) for n, l in layers.items() if n in rules["layers"]},
        run_at=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        seconds=round(time.perf_counter() - started, 3),
        source=source,
        layers={n: l for n, l in layers.items() if n in rules["layers"]},
    )
