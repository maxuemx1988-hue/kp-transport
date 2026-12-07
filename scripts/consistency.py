"""Cheap cross-file checks before registration and during audit.

These checks validate declared metadata, not the scientific choice of a window.
Optional geometry labels remain optional; when present they must mean the actual
L/W, even if a human-readable device label is itself stale.
"""
from __future__ import annotations

import re


def dimensions(geometry):
    if isinstance(geometry, str):
        match = re.fullmatch(r"L(\d+)W(\d+(?:x\d+)*)", geometry)
        if not match:
            return None
        return int(match[1]), tuple(int(x) for x in match[2].split("x"))
    if isinstance(geometry, dict) and "L" in geometry and "W" in geometry:
        width = geometry["W"]
        width = width if isinstance(width, (tuple, list)) else [width]
        return int(geometry["L"]), tuple(int(x) for x in width)
    return None


def rung_dimensions(rung):
    if isinstance(rung, dict):
        label = rung.get('label')
        L, W = rung.get('L'), rung.get('W')
    else:
        label, L, W = str(rung), None, None
    if L is None or W is None:
        parsed = dimensions(label)
        if parsed is None:
            return None
        L, widths = parsed
        W = widths[0] if len(widths) == 1 else list(widths)
    widths = W if isinstance(W, (list, tuple)) else [W]
    return {'label': label or f"L{L}W{''.join(str(x) for x in widths)}",
            'L': int(L), 'W': tuple(int(x) for x in widths)}


def plateau_problems(spec, plateau):
    target = (spec.get("targets") or {}).get("geometry") or {}
    actual = dimensions(target)
    problems = []
    if actual is None:
        return ["targets.geometry needs L and W for plateau consistency"]
    label = target.get("label")
    parsed_label = dimensions(label)
    if parsed_label is not None and parsed_label != actual:
        problems.append(f"targets.geometry.label={label!r} disagrees with actual L/W={actual}")
    grid = (spec.get("targets") or {}).get("w_grid") or []
    for item in plateau.get("items") or []:
        prefix = f"plateau {item.get('id', '?')}"
        declared = item.get("geometry")
        if declared is not None:
            parsed = dimensions(declared)
            # Custom labels may match an actual custom device label. Structured
            # L/W labels must be compared numerically, never only by name.
            if parsed is not None:
                if parsed != actual:
                    problems.append(f"{prefix}: geometry={declared!r} != targets.geometry L/W={actual}")
            elif not isinstance(declared, str) or declared != label:
                problems.append(f"{prefix}: geometry={declared!r} is not the active geometry or label")
        if not item.get("w"):
            problems.append(f"{prefix}: window is empty")
        else:
            missing = [w for w in item["w"] if not any(abs(float(w) - float(g)) < 1e-9 for g in grid)]
            if missing:
                problems.append(f"{prefix}: window points {missing} are not on targets.w_grid")
    return problems
