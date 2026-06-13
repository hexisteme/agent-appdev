"""Forbidden-pattern static analysis (BUILD_PROMPT §3 G4).

Encodes the hard "절대 금지" list from .claude/rules/workflow.md and
api-security.md as deterministic, line-level checks. A non-empty finding list
blocks the gate that produced the code — the rule is enforced by the type
pipeline, not by a reviewer remembering to look.

These are intentionally conservative heuristics over source *text* (no full
parse): they err toward flagging, because at a ship gate a false alarm costs a
glance while a missed force-unwrap costs a crash. Each finding cites file:line.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Violation:
    """One forbidden-pattern hit. `kind` is the rule; cite is file:line."""

    kind: str
    file: str
    line: int
    snippet: str

    def __str__(self) -> str:
        return f"[{self.kind}] {self.file}:{self.line}  {self.snippet.strip()}"


# A Swift force-unwrap: an identifier / closing bracket / paren immediately
# followed by `!`, where the `!` is NOT `!=` and not a leading logical-not.
# Excludes `try!`-free common false positives like `foo != bar` and `!flag`.
_FORCE_UNWRAP = re.compile(r"(?<![=!<>+\-*/%&|^])[\w\)\]]\!(?!=)")

# A debug print left in: Swift `print(` or Python `print(` at statement level.
_DEBUG_PRINT = re.compile(r"(?<![\w.])print\s*\(")

# Off-main-thread UI: a UI mutation that appears inside a background-dispatch
# context. Heuristic — flags a line that both dispatches to a non-main queue and
# touches a UI property on the same line (the common copy-paste mistake).
_BACKGROUND_DISPATCH = re.compile(r"DispatchQueue\.global|\.background\)|Task\.detached")
_UI_MUTATION = re.compile(r"\b(self\.)?(view|label|button|image|text|frame|backgroundColor"
                          r"|isHidden|alpha)\b\s*=|\.reloadData\(|setNeedsLayout\(")

# Hardcoded secrets: an assignment of a string literal to a secret-named symbol,
# or a recognisable key token anywhere (api-security.md).
_SECRET_ASSIGN = re.compile(
    r"""(?ix)
    \b(api[_-]?key|secret|token|password|passwd|access[_-]?key|private[_-]?key)\b
    \s*[:=]\s*
    ["'][^"']{6,}["']
    """
)
_SECRET_TOKEN = re.compile(
    r"""(?x)
    \b(
        sk-[A-Za-z0-9]{16,}      # OpenAI-style
      | ghp_[A-Za-z0-9]{20,}     # GitHub PAT
      | AKIA[A-Z0-9]{12,}        # AWS access key id
      | xox[baprs]-[A-Za-z0-9-]{10,}  # Slack
      | AIza[0-9A-Za-z\-_]{35}        # Google API key (self-review R3 D7)
    )\b
    """
)

# Placeholder values that are NOT real secrets — skip to avoid false alarms on
# templates / examples.
_SECRET_PLACEHOLDER = re.compile(
    r"(?i)(your[_-]?\w*key|placeholder|example|xxxx|<[^>]+>|\.\.\.|here)"
)


def _comment_prefix(stripped: str, file: str) -> bool:
    """True if the line is a pure comment (so we don't flag commentary)."""
    if file.endswith(".py"):
        return stripped.startswith("#")
    return stripped.startswith("//") or stripped.startswith("*") or stripped.startswith("/*")


def scan_text(source: str, file: str = "<memory>") -> list[Violation]:
    """Scan one source blob, returning every forbidden-pattern hit with cite."""
    findings: list[Violation] = []
    is_swift = file.endswith(".swift")
    for lineno, raw in enumerate(source.splitlines(), start=1):
        stripped = raw.strip()
        if not stripped:
            continue
        is_comment = _comment_prefix(stripped, file)

        # Force-unwrap is a Swift-specific crash risk (workflow.md 절대 금지).
        if is_swift and not is_comment and _FORCE_UNWRAP.search(raw):
            findings.append(Violation("force_unwrap", file, lineno, raw))

        # Debug print left in committed code.
        if not is_comment and _DEBUG_PRINT.search(raw):
            findings.append(Violation("debug_print", file, lineno, raw))

        # Off-main-thread UI mutation (heuristic).
        if not is_comment and _BACKGROUND_DISPATCH.search(raw) and _UI_MUTATION.search(raw):
            findings.append(Violation("offmain_ui", file, lineno, raw))

        # Hardcoded secret.
        if not is_comment and (_SECRET_ASSIGN.search(raw) or _SECRET_TOKEN.search(raw)):
            if not _SECRET_PLACEHOLDER.search(raw):
                findings.append(Violation("hardcoded_secret", file, lineno, raw))
    return findings


# ── SymbolResolutionCheck (corpus-level, Tier0 #2) ───────────────────────────────
# Line-level scans cannot catch "Backend.swift calls LedgerStore.fetchPending() but
# no file declares LedgerStore" — a compile-time break that passes every gate today.
# This is a CORPUS check: collect declared types across ALL artifacts, then flag a
# PascalCase type *reference* that is neither declared nor a known SDK type.
#
# Swift has no Python-`ast` parser available (stdlib-only), so this is a conservative
# heuristic over text. A false positive here BLOCKS a green gate (costlier than a
# missed force-unwrap glance), so it is the MOST conservative check: SCREAMING_CASE
# and single-letter generics are excluded, and the SDK allowlist errs toward
# completeness. It flags undefined *types*, not member-level resolution.

# Declared-type keywords + the iOS SDK surface agent_appdev targets (glossary-ios).
_SWIFT_KNOWN_TYPES = frozenset({
    # stdlib scalars / containers / protocols
    "String", "Int", "Int8", "Int16", "Int32", "Int64", "UInt", "UInt8", "UInt16",
    "UInt32", "UInt64", "Double", "Float", "Float16", "CGFloat", "Bool", "Character",
    "Substring", "Unicode", "Array", "Dictionary", "Set", "Optional", "Result",
    "Range", "ClosedRange", "Slice", "Void", "Any", "AnyObject", "AnyHashable", "Self",
    "Never", "Comparable", "Equatable", "Hashable", "Codable", "Encodable", "Decodable",
    "Identifiable", "Sendable", "Error", "CaseIterable", "Collection", "Sequence",
    "IteratorProtocol", "RawRepresentable", "CustomStringConvertible", "Numeric",
    "ExpressibleByStringLiteral", "BinaryInteger", "BinaryFloatingPoint", "Element",
    "Key", "Value", "Index", "Iterator", "Output", "Failure", "Task", "Actor",
    "AsyncStream", "AsyncThrowingStream", "AsyncSequence", "Continuation", "Duration",
    "Clock", "OptionSet", "Hasher", "KeyPath", "WritableKeyPath", "PartialKeyPath",
    "MainActor", "GlobalActor", "TaskGroup", "TaskPriority", "CheckedContinuation",
    # Foundation
    "Date", "Data", "URL", "UUID", "URLSession", "URLRequest", "URLResponse",
    "URLComponents", "HTTPURLResponse", "JSONDecoder", "JSONEncoder", "JSONSerialization",
    "PropertyListDecoder", "DateFormatter", "ISO8601DateFormatter", "NumberFormatter",
    "DateComponents", "DateInterval", "Calendar", "TimeZone", "Locale", "Measurement",
    "Unit", "Notification", "NotificationCenter", "FileManager", "Bundle", "UserDefaults",
    "ProcessInfo", "Decimal", "NSDecimalNumber", "NSObject", "NSNumber", "NSString", "NSError",
    "NSAttributedString", "AttributedString", "CharacterSet", "IndexSet", "OperationQueue",
    "Operation", "Timer", "RunLoop", "Thread", "DispatchQueue", "DispatchGroup",
    "DispatchTime", "DispatchWorkItem", "FileHandle", "Pipe", "Progress", "Logger", "OSLog",
    # SwiftUI
    "View", "Text", "Image", "Button", "Label", "Link", "VStack", "HStack", "ZStack",
    "LazyVStack", "LazyHStack", "LazyVGrid", "LazyHGrid", "GridItem", "Grid", "GridRow",
    "List", "ForEach", "ScrollView", "NavigationStack", "NavigationSplitView",
    "NavigationLink", "NavigationPath", "TabView", "Tab", "Form", "Section", "Group",
    "GroupBox", "DisclosureGroup", "Toggle", "Picker", "DatePicker", "Slider", "Stepper",
    "TextField", "SecureField", "TextEditor", "Menu", "Gauge", "ProgressView", "Spacer",
    "Divider", "Color", "Font", "Gradient", "LinearGradient", "Angle", "RadialGradient",
    "AngularGradient", "Material", "Shadow", "RoundedRectangle", "Rectangle", "Circle",
    "Ellipse", "Capsule", "Path", "Shape", "Canvas", "TimelineView", "GeometryReader",
    "GeometryProxy", "Alignment", "Edge", "EdgeInsets", "Axis", "HorizontalAlignment",
    "VerticalAlignment", "UnitPoint", "Anchor", "CGSize", "CGPoint", "CGRect", "CGVector",
    "State", "Binding", "StateObject", "ObservedObject", "EnvironmentObject", "Environment",
    "Published", "ObservableObject", "FocusState", "AppStorage", "SceneStorage", "Namespace",
    "Bindable", "ViewBuilder", "ToolbarItem", "ToolbarItemGroup", "ToolbarContentBuilder",
    "Animation", "Transaction", "Transition", "AnyTransition", "Scene", "WindowGroup", "App",
    "Commands", "KeyboardShortcut", "PreferenceKey", "EnvironmentKey", "GraphicsContext",
    "ContentUnavailableView", "ShareLink", "Table", "TableColumn", "DragGesture",
    "TapGesture", "LongPressGesture", "MagnificationGesture", "RotationGesture", "Gesture",
    # SwiftData
    "Model", "ModelContainer", "ModelContext", "ModelConfiguration", "Schema", "Query",
    "FetchDescriptor", "PersistentModel", "PersistentIdentifier", "SortDescriptor", "Predicate",
    "Relationship", "Attribute", "Transient", "VersionedSchema", "SchemaMigrationPlan",
    "MigrationStage", "Swift", "XCTestCase", "XCTest", "Test", "Suite",
    # Combine
    "Publisher", "Subject", "AnyCancellable", "Cancellable", "PassthroughSubject",
    "CurrentValueSubject", "Future", "Just", "Deferred", "AnyPublisher",
    # UIKit / Core* (common)
    "UIView", "UIViewController", "UIColor", "UIImage", "UIFont", "UIDevice", "UIScreen",
    "UIApplication", "UINavigationController", "UITableView", "UICollectionView", "UILabel",
    "UIButton", "UIImageView", "UIScrollView", "UIStackView", "UIBezierPath", "UIEdgeInsets",
    "CALayer", "CAShapeLayer", "CAGradientLayer", "CGColor", "CGImage", "CGPath",
    # AppIntents / WidgetKit / StoreKit / BG (glossary-ios)
    "AppIntent", "AppShortcut", "AppShortcutsProvider", "IntentResult", "WidgetBundle",
    "Widget", "TimelineProvider", "TimelineEntry", "Timeline", "WidgetConfiguration",
    "Product", "SKError", "Entitlement", "BGTaskScheduler", "BGAppRefreshTask",
    # Charts / MapKit / PhotosUI / SwiftUI 2024+ surface (self-review R3 D6). These
    # current Apple types in type positions ([BarMark], -> AsyncImage, : ColorScheme)
    # were flagged undefined_symbol and BLOCKED a green gate — the worst case this
    # corpus check names. Allowlisting kills that FP. Ambiguous domain words
    # (Map/Chart/Marker/Annotation/Observable/CodingKeys) are deliberately OMITTED
    # (H3 gemma4 caution): their common usage is call-form/declared-locally — already
    # clean — so a user-defined one of those names stays catchable (recall preserved).
    "BarMark", "LineMark", "PointMark", "AreaMark", "RuleMark", "RectangleMark",
    "ChartProxy", "PlotDimension", "MapCameraPosition", "MapContentBuilder",
    "MapPolyline", "MapPolygon", "MapCircle", "MapProxy", "MapReader",
    "PhotosPicker", "PhotosPickerItem", "AsyncImage", "AsyncImagePhase",
    "ColorScheme", "EnvironmentValues", "ViewModifier", "LocalizedStringKey",
    "DynamicTypeSize", "ScrollViewProxy", "ScrollViewReader", "FetchedResults",
    "ContentTransition", "SymbolRenderingMode", "RedactionReasons",
})

_TYPE_DECL = re.compile(r"\b(?:class|struct|enum|protocol|actor|typealias)\s+([A-Z]\w*)")
# Generic parameter lists on a declaration: capture the `<...>` so `T`/`Element`
# declared as a generic param are not mistaken for an undefined type reference.
_GENERIC_DECL = re.compile(r"\b(?:func|struct|class|enum|typealias|init)\b[^<\n{]*<([^>]+)>")
_STRING_LIT = re.compile(r'"(?:[^"\\]|\\.)*"')

# A candidate type token: UpperCamelCase that contains at least one lowercase letter
# (so SCREAMING_CASE constants and single-letter generics never match).
_CAND = r"([A-Z][A-Za-z0-9]*[a-z][A-Za-z0-9]*)"
# Type *positions* only — deliberately NOT bare `Type(` (that conflates a type init
# with a PascalCase function/macro call: XCTAssertEqual(), NSDecimalRound(), #Preview,
# @MainActor — 16 false positives in the demo). Static access / annotation /
# conformance / return / generic / element are high-precision type positions. `@`/`#`
# leading excluded so attributes and macros are never read as type references.
_REF_PATTERNS = (
    re.compile(r"(?<![@#.\w])" + _CAND + r"\s*\."),   # Type.member  (static access)
    re.compile(r":\s*" + _CAND),                      # : Type       (annotation/conformance)
    re.compile(r"->\s*" + _CAND),                     # -> Type      (return)
    re.compile(r"[<\[]\s*" + _CAND),                  # <Type        or  [Type
)


def _collect_declared_types(files: dict[str, str]) -> set[str]:
    """Union of every type/generic-param name declared across all artifacts."""
    declared: set[str] = set()
    for source in files.values():
        for m in _TYPE_DECL.finditer(source):
            declared.add(m.group(1))
        for m in _GENERIC_DECL.finditer(source):
            for part in m.group(1).split(","):
                name = part.split(":")[0].strip()  # drop `T: Constraint`
                if name:
                    declared.add(name)
    return declared


def scan_symbols(files: dict[str, str]) -> list[Violation]:
    """Flag PascalCase type references that are neither declared in any artifact
    nor a known SDK type — the undefined-symbol compile break line scans miss.

    Conservative: reports one `undefined_symbol` Violation per unique undefined
    type (first cite), only for `.swift` artifacts."""
    swift = {p: s for p, s in files.items() if p.endswith(".swift")}
    if not swift:
        return []
    declared = _collect_declared_types(swift)
    seen: set[str] = set()
    findings: list[Violation] = []
    for path, source in swift.items():
        for lineno, raw in enumerate(source.splitlines(), start=1):
            stripped = raw.strip()
            if not stripped or stripped.startswith("import") or _comment_prefix(stripped, path):
                continue
            scrub = _STRING_LIT.sub('""', raw)  # don't read type names out of strings
            for pat in _REF_PATTERNS:
                for m in pat.finditer(scrub):
                    name = m.group(1)
                    if name in declared or name in _SWIFT_KNOWN_TYPES or name in seen:
                        continue
                    seen.add(name)
                    findings.append(Violation("undefined_symbol", path, lineno, raw))
    return findings


# ── ConcurrencyContractCheck (Swift 6, Tier2→워커단독 재분류) ─────────────────────
# Enforces the glossary-ios concurrency domain (MainActorCallback / SendableConformance)
# the gate only *named* before. Same FP-precision discipline as SymbolResolutionCheck:
# a false positive blocks a green gate, so only high-precision positions are flagged.
# Sendable-capture violations are intentionally NOT checked — text cannot tell a
# value-type capture from a reference one without a real type checker (#5a replay
# territory), and a guess there would wrongly block green.

# An @MainActor-isolated declaration name (func/var/property). Corpus-level: a call
# to one of these inside a background-dispatch line is the off-main-actor mistake.
_MAINACTOR_DECL = re.compile(r"@MainActor[\s\n]+(?:[\w@]+\s+)*(?:func|var|let)\s+(\w+)")
# An `async` function declaration (not the call site). `await` is required at calls.
_ASYNC_FUNC_DECL = re.compile(r"\bfunc\s+(\w+)\s*\([^)]*\)\s*(?:async|async\s+throws)\b")


def _collect_mainactor_names(files: dict[str, str]) -> set[str]:
    names: set[str] = set()
    for src in files.values():
        names.update(m.group(1) for m in _MAINACTOR_DECL.finditer(src))
    return names


def _collect_async_func_names(files: dict[str, str]) -> set[str]:
    names: set[str] = set()
    for src in files.values():
        names.update(m.group(1) for m in _ASYNC_FUNC_DECL.finditer(src))
    return names


def scan_concurrency(files: dict[str, str]) -> list[Violation]:
    """Flag Swift 6 concurrency violations across all .swift artifacts.

    - offmain_actor: a call to an @MainActor-isolated declaration on a line that also
      dispatches to a background queue (the off-main-actor copy-paste mistake).
    - missing_await: a call to a function the corpus declares `async`, with no
      `await` on that call (high-precision: requires the async declaration to exist).
    Conservative — only positions text can resolve reliably."""
    swift = {p: s for p, s in files.items() if p.endswith(".swift")}
    if not swift:
        return []
    mainactor = _collect_mainactor_names(swift)
    async_funcs = _collect_async_func_names(swift)
    findings: list[Violation] = []
    for path, source in swift.items():
        for lineno, raw in enumerate(source.splitlines(), start=1):
            stripped = raw.strip()
            if not stripped or _comment_prefix(stripped, path):
                continue
            scrub = _STRING_LIT.sub('""', raw)

            # off-main-actor: background dispatch + @MainActor call on the same line.
            if mainactor and _BACKGROUND_DISPATCH.search(scrub):
                for name in mainactor:
                    if re.search(r"(?<![.\w])" + re.escape(name) + r"\s*\(", scrub):
                        findings.append(Violation("offmain_actor", path, lineno, raw))
                        break

            # missing await: call to a corpus-declared async func without await.
            if async_funcs:
                for name in async_funcs:
                    # Skip this name's OWN declaration site (`func NAME(`), but a call
                    # to NAME elsewhere on a line that also declares a *different* func
                    # (e.g. `func run() async { let n = fetchLedger() }`) still counts.
                    if re.search(r"\bfunc\s+" + re.escape(name) + r"\s*\(", scrub):
                        continue
                    call = re.search(r"(?<![.\w])" + re.escape(name) + r"\s*\(", scrub)
                    if call and not re.search(r"\bawait\s+" + re.escape(name) + r"\b", scrub):
                        findings.append(Violation("missing_await", path, lineno, raw))
                        break
    return findings


def scan_files(files: dict[str, str]) -> list[Violation]:
    """Scan a {path: source} map (the artifacts a BUILD subagent produced).

    Line-level forbidden-pattern checks + corpus-level SymbolResolutionCheck +
    ConcurrencyContractCheck."""
    findings: list[Violation] = []
    for path, source in files.items():
        findings.extend(scan_text(source, file=path))
    findings.extend(scan_symbols(files))
    findings.extend(scan_concurrency(files))
    return findings
