"""Project-wide constants and paths.

The bus layout follows /Volumes/EXT_SSD/bot/.orchestra/PROTOCOL.md (v1). Paths
are resolved relative to this repo so the worker is location-independent."""

from __future__ import annotations

from pathlib import Path

# --- Repo + data paths ---
REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = REPO_ROOT / "data"
LEDGER_DB = DATA_DIR / "build_ledger.sqlite"
SUBAGENT_PROMPTS_DIR = REPO_ROOT / "subagents"

# --- Orchestra bus paths (PROTOCOL.md §0) ---
BUS_ROOT = REPO_ROOT.parent / ".orchestra"
REGISTRY_DIR = BUS_ROOT / "registry"
TASKS_DIR = BUS_ROOT / "tasks"
RESULTS_DIR = BUS_ROOT / "results"
LOG_DIR = BUS_ROOT / "log"

AGENT_NAME = "agent_appdev"

# Capabilities advertised in registry/agent_appdev.json (BUILD_PROMPT §6).
CAPABILITIES = (
    "architect",
    "data_model",
    "backend",
    "frontend",
    "server_infra",
    "testing",
    "ship_gate",
)

# vibe-to-ship quality bars checked at G6 SHIP-GATE (7 areas).
SHIP_QUALITY_BARS = (
    "first_entry",     # 첫 진입
    "error_state",     # 에러
    "empty_state",     # 빈 상태
    "loading_state",   # 로딩
    "accessibility",   # 접근성
    "polish",          # 폴리시
    "reference_taste", # reference 비교
)
