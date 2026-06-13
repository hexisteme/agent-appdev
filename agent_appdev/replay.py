"""EvidenceReplayGate — re-run code artifacts for real verification (Tier1 #5a).

The last anti-sandcastle hole: `GateResult.evidence` is a *string* a subagent
claimed ("backend tests green"); the gate trusts it. This module optionally
*replays* a real `swiftc -typecheck` over the artifacts to upgrade evidence from
claimed to verified.

It is a SEAM, advisory by default. `ReplayConfig(toolchain=None)` (the default)
means no build env is wired → replay is SKIPPED and only annotates the gate; it
never blocks green (a missing/half-baked env must not produce false failures,
mirroring the static-check lesson). The hub wires a real toolchain + iOS SDK +
target to make it enforcing: by configuring it, the hub vouches the env is
correct, so a typecheck failure is real, not a fragment false-positive.

APFS-safe: temp files go on the same filesystem as this package (EXT_SSD), never
the internal disk (2026-04-21 incident). Typecheck is lightweight (no model
memory), but the rule holds.

dependency: 0 (stdlib subprocess/tempfile/shutil only).
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

# Temp root on the same volume as the installed package (EXT_SSD), not /tmp.
_PKG_DIR = Path(__file__).resolve().parent
_TMP_ROOT = _PKG_DIR.parent / ".replay_tmp"


@dataclass(frozen=True)
class ReplayConfig:
    """How (and whether) to re-run artifacts for real verification — a seam.

    Default `toolchain=None` = unconfigured = advisory (skip, never block). The hub
    sets a real toolchain (+ sdk/target for iOS SDK frameworks) to enable enforcing
    typecheck. `sdk`/`target` come from `xcrun --show-sdk-path` / a target triple
    and are required for SwiftUI/SwiftData artifacts (Foundation-only typechecks
    without them)."""

    toolchain: str | None = None      # e.g. "/usr/bin/swiftc"; None = unconfigured
    sdk: str | None = None            # iOS SDK sysroot (xcrun --sdk iphonesimulator --show-sdk-path)
    target: str | None = None         # e.g. "arm64-apple-ios18.0-simulator"
    extra_args: tuple[str, ...] = field(default_factory=tuple)
    timeout_s: int = 60


@dataclass(frozen=True)
class ReplayResult:
    """Outcome of a replay attempt. status ∈ {skipped, ok, failed}."""

    status: str
    reason: str = ""
    errors: tuple[str, ...] = field(default_factory=tuple)

    @property
    def is_skip(self) -> bool:
        return self.status == "skipped"

    @property
    def ok(self) -> bool:
        return self.status == "ok"


def _unique_flat_names(rels) -> dict[str, str]:
    """Map each relative path to a UNIQUE flattened temp-file name, deterministically.

    Flattening with rel.replace(os.sep, '_') alone can collide ('a/b.swift' and
    'a_b.swift' both -> 'a_b.swift'), silently overwriting one artifact so swiftc
    typechecks fewer files than supplied — a quiet weakening of the evidence
    (self-review R5 D12, anti-silent doctrine). Sorted iteration keeps it
    deterministic (no hash()/clock); collisions get an incrementing prefix."""
    used: set[str] = set()
    mapping: dict[str, str] = {}
    for rel in sorted(rels):
        base = rel.replace(os.sep, "_")
        safe, n = base, 1
        while safe in used:
            safe = f"{n}_{base}"
            n += 1
        used.add(safe)
        mapping[rel] = safe
    return mapping


def replay_typecheck(artifacts: dict[str, str], config: ReplayConfig | None) -> ReplayResult:
    """Replay `swiftc -typecheck` over the Swift artifacts.

    Returns `skipped` (advisory — never blocks) when there is no build env wired,
    no toolchain, or no Swift artifacts. Returns `ok`/`failed` only when a
    toolchain is actually configured and runnable."""
    swift = {p: s for p, s in artifacts.items() if p.endswith(".swift")}
    if not swift:
        return ReplayResult("skipped", "no .swift artifacts")
    if config is None or not config.toolchain:
        return ReplayResult("skipped", "no build env configured (seam unconfigured — advisory)")
    if not Path(config.toolchain).exists():
        return ReplayResult("skipped", f"toolchain not found: {config.toolchain}")

    _TMP_ROOT.mkdir(parents=True, exist_ok=True)
    workdir = Path(tempfile.mkdtemp(prefix="typecheck_", dir=_TMP_ROOT))
    try:
        paths: list[str] = []
        # Flatten relative paths to temp-file names, de-duplicating collisions so no
        # artifact is silently dropped (D12). Nested dirs aren't created; cites stay
        # readable (only collisions get a numeric prefix).
        names = _unique_flat_names(swift.keys())
        for rel, src in swift.items():
            fp = workdir / names[rel]
            fp.write_text(src, encoding="utf-8")
            paths.append(str(fp))
        cmd = [config.toolchain, "-typecheck", *paths]
        if config.sdk:
            cmd += ["-sdk", config.sdk]
        if config.target:
            cmd += ["-target", config.target]
        cmd += list(config.extra_args)
        try:
            proc = subprocess.run(
                cmd, capture_output=True, text=True, timeout=config.timeout_s, check=False
            )
        except subprocess.TimeoutExpired:
            return ReplayResult("skipped", f"typecheck timed out (> {config.timeout_s}s)")
        except OSError as e:
            return ReplayResult("skipped", f"toolchain not runnable: {e}")
        if proc.returncode == 0:
            return ReplayResult("ok", "swiftc -typecheck passed")
        errors = tuple(
            ln.strip() for ln in proc.stderr.splitlines() if ": error:" in ln
        ) or (f"swiftc exit {proc.returncode}",)
        return ReplayResult("failed", "swiftc -typecheck failed", errors=errors)
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
        # Remove the temp root too if no concurrent call left a subdir (race-safe:
        # rmdir fails harmlessly when non-empty). Avoids an orphan empty dir.
        try:
            _TMP_ROOT.rmdir()
        except OSError:
            pass
