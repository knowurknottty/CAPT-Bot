"""Bot-side tool-intent pre-gate (advisory only).

Adapted from andrewyng/openworker (coworker/permissions.py, coworker/risk.py),
MIT license — see THIRD_PARTY_NOTICES.md. This is a port of the *judgment* layer
only: OpenWorker's sandbox-mutation callables, bypass modes, and durable grant
stores are deliberately not carried over.

R5 boundary, read before touching this file: the pre-gate produces advisory
:class:`Decision` objects for Bot cognition. ``allowed=True`` means "forward to
CAPT admission as low-risk", never "execute". ``needs_user=True`` means "route to
CAPT HumanApproval". This module never executes, never mutates, never mints a
durable grant, and never clears a floor. Actual authority lives in CAPT.
"""
from __future__ import annotations

import re
import shlex
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Tuple
from urllib.parse import urlsplit

_SOURCE = "andrewyng/openworker coworker/permissions.py + coworker/risk.py (MIT)"


class RiskClass(str, Enum):
    """Intrinsic side-effect category of a proposed tool call."""
    READ = "read"            # no side effects — always forwarded
    EGRESS = "egress"        # reaches the network; the request itself can carry data off
    WRITE_LOCAL = "write_local"  # mutates the workspace — path-scoped
    EXEC = "exec"            # runs commands — prefix-gated
    EXTERNAL = "external"    # side effects off the machine — HumanApproval territory


# Higher = stricter. Overrides may only ever *tighten*, never loosen.
_STRICTNESS: Dict[RiskClass, int] = {
    RiskClass.READ: 0,
    RiskClass.EGRESS: 1,
    RiskClass.EXTERNAL: 2,
    RiskClass.WRITE_LOCAL: 3,
    RiskClass.EXEC: 3,
}

WRITE_TOOLS = {"write_file", "replace_in_file", "apply_patch", "apply_unified_diff"}
SHELL_TOOL = "run_shell"
# Model-chosen free text sent to a fixed destination is egress, not a read: the
# query itself is the outbound channel (OpenWorker OPE-117 lesson).
EGRESS_TOOLS = {"web_fetch", "web_search", "browser_open_url"}

# Authority that outlives the session: instructions the Bot follows later, or a
# task that runs on its own afterwards. The pre-gate never clears these — the
# same floor as deferred-execution files, for the same reason: the effect lands
# after the conversation that authorised it has ended.
PERSISTENT_AUTHORITY_TOOLS = {
    "save_skill",
    "create_scheduled_task",
    "update_scheduled_task",
    "delete_scheduled_task",
}

NETWORK_ACCESS_TOOL = "request_network_access"
NETWORK_ACCESS_MAX_HOSTS = 5


@dataclass
class Decision:
    """Advisory pre-gate verdict. The Bot acts on it as routing advice only."""
    allowed: bool
    reason: str = ""
    needs_user: bool = False      # True -> route to CAPT HumanApproval
    human_only: bool = False      # reserved for a person; auto-reviewers must not touch
    rule: str = ""                # standing rule that allowed it, for the receipt
    site: str = ""                # egress host that stopped the call
    network_hosts: Tuple[str, ...] = ()


class Mode(str, Enum):
    """Bot cognition postures. There are deliberately no bypass modes here."""
    DISCUSS = "discuss"          # read-only: every consequential call is denied
    PLAN = "plan"                # read-only: drives a propose-plan flow instead
    INTERACTIVE = "interactive"  # reads forward; writes/commands/external ask
    AUTO_APPROVE = "auto-approve"  # a reviewer may turn ask -> allow, never blocked -> allow
    CUSTOM = "custom"            # interactive + config auto-allow tools


RiskOverrides = Callable[[str], Optional[RiskClass]]


def _mcp_floor(tool_name: str, metadata: Optional[Mapping[str, Any]]) -> Optional[RiskClass]:
    """Third-party MCP tools are EXTERNAL, always: their effects are a stranger's
    claim — we cannot tell a read from a write wearing a read's name."""
    if metadata is None:
        return RiskClass.EXTERNAL if tool_name.startswith("mcp__") else None
    if metadata.get("category") == "mcp":
        return RiskClass.EXTERNAL
    return None


_BASE: Dict[str, RiskClass] = {
    **{name: RiskClass.WRITE_LOCAL for name in WRITE_TOOLS},
    SHELL_TOOL: RiskClass.EXEC,
    **{name: RiskClass.EGRESS for name in EGRESS_TOOLS},
}


def classify(tool_name: str, metadata: Optional[Mapping[str, Any]] = None,
             overrides: Optional[RiskOverrides] = None) -> RiskClass:
    """Effective risk of a proposed tool call. An override may tighten a tool's
    class but never loosen a floored one (built-in writes/exec/egress, catalog
    writes, third-party MCP). Downgrading a write to a read is refused here."""
    base = _BASE.get(tool_name) or _mcp_floor(tool_name, metadata)
    if overrides is not None:
        ov = overrides(tool_name)
        if ov is not None and (base is None or _STRICTNESS[ov] >= _STRICTNESS[base]):
            return ov
    if base is not None:
        return base
    if bool((metadata or {}).get("requires_approval")):
        return RiskClass.EXTERNAL
    return RiskClass.READ


def is_consequential(risk: RiskClass) -> bool:
    return risk is not RiskClass.READ


# -- command-prefix safety (argument-pattern refinement) ------------------------

# Constructs whose *contents* we cannot evaluate: a command carrying one is never
# eligible for prefix auto-forward.
_OPAQUE_CONSTRUCTS = ("`", "$(", "$", ">", "<", "(")
# Separators that chain several commands into one string. Each part is checked
# independently — over-splitting only ever produces MORE parts to justify.
_SEPARATORS = ("&&", "||", ";", "|&", "|", "&", "\n", "\r")
# Programs that run *another* program named in their arguments: a prefix rule on
# the outer program can never vouch for the inner one.
_ARG_EXECUTORS = {
    "xargs", "env", "nohup", "nice", "stdbuf", "timeout", "watch", "sudo", "doas",
    "ssh", "docker", "podman", "kubectl", "npx", "pnpx", "bunx", "uvx",
}
# Interpreters carrying inline code, e.g. `python -c "..."`.
_INLINE_CODE_FLAGS = {"-c", "-e", "--eval", "--command", "-Command", "-EncodedCommand"}
_INTERPRETERS = {
    "sh", "bash", "zsh", "dash", "ksh", "fish", "powershell", "pwsh", "cmd",
    "python", "python3", "node", "deno", "bun", "ruby", "perl", "php",
}
# Flags that turn a search/list tool into an execution, deletion, or file-writing tool.
_DANGEROUS_FLAGS = {"-exec", "-execdir", "-delete", "-ok", "-okdir", "-fprintf",
                    "-fprint", "-fprint0", "-fls"}


def _split_commands(command: str) -> List[str]:
    parts = [command]
    for sep in _SEPARATORS:
        parts = [chunk for part in parts for chunk in part.split(sep)]
    return [p.strip() for p in parts if p.strip()]


def _is_prefix_eligible(argv: List[str]) -> bool:
    """False when a parsed command can never be vouched for by a prefix rule,
    because it runs code the rule never saw."""
    if not argv:
        return False
    program = Path(argv[0]).name.lower()
    program = program[:-4] if program.endswith(".exe") else program
    if program in _ARG_EXECUTORS:
        return False
    if program in _INTERPRETERS and any(a in _INLINE_CODE_FLAGS for a in argv[1:]):
        return False
    if any(a.lower() in _DANGEROUS_FLAGS for a in argv[1:]):
        return False
    return True


def _command_allowed(command: str, prefixes: List[str]) -> Tuple[bool, str]:
    """True when *every* part of a compound command matches a parsed-word
    prefix rule and contains no opaque construct. ``git status`` covers
    ``git status -s``, never ``git statusfoo``."""
    parts = [p for p in _split_commands(command) if p]
    if not parts:
        return False, "empty command"
    for part in parts:
        if any(c in part for c in _OPAQUE_CONSTRUCTS):
            return False, "opaque construct in: %s" % part[:60]
        try:
            argv = shlex.split(part, posix=True)
        except ValueError:
            return False, "unparseable command part"
        if not _is_prefix_eligible(argv):
            return False, "not prefix-eligible: %s" % (argv[0] if argv else "?")
        words = argv
        if not any(words[: len(p.split())] == p.split() for p in prefixes):
            return False, "no prefix rule for: %s" % " ".join(words[:2])
    return True, ""


# -- write path scoping ----------------------------------------------------------

def write_paths(tool_name: str, arguments: Mapping[str, Any]) -> Tuple[List[str], bool]:
    """(paths, located): paths a write tool would touch. Unknown write tool ->
    located=False so the caller fails closed rather than skipping scoping."""
    if tool_name in ("write_file", "replace_in_file"):
        path = arguments.get("path")
        return ([str(path)], True) if path else ([], False)
    if tool_name == "apply_patch":
        paths: List[str] = []
        for line in str(arguments.get("patch", "")).splitlines():
            m = re.match(r"\*\*\*\s+(?:Add|Update|Delete)\s+File:\s*(.+)", line)
            if m:
                paths.append(m.group(1).strip())
            m2 = re.match(r"\*\*\*\s+Move\s+to:\s*(.+)", line)
            if m2:
                paths.append(m2.group(1).strip())
        return paths, True
    if tool_name == "apply_unified_diff":
        paths = [m.group(1) for m in re.finditer(r"^\+\+\+\s+b/(.+)$",
                 str(arguments.get("diff", "")), re.M)]
        return [p for p in paths if p != "/dev/null"], True
    return [], False


# Deferred-execution files: hooks/CI that run on their own after this session.
# The same floor as persistent-authority tools — the bearer isn't in the room.
_DEFERRED_EXEC_PATTERNS = (
    "/.git/hooks/", "/.github/workflows/", "/.gitlab-ci.yml", "/Jenkinsfile",
    "/.pre-commit-config.yaml", "/.husky/", "/.circleci/", "/.travis.yml",
)


def _is_deferred_execution_path(path: str) -> bool:
    return any(pat in ("/" + path.lstrip("/")) for pat in _DEFERRED_EXEC_PATTERNS)


def _egress_host(arguments: Mapping[str, Any]) -> Optional[str]:
    for key in ("url", "site", "domain"):
        value = arguments.get(key)
        if value:
            try:
                return urlsplit(str(value)).hostname or str(value).strip().lower()
            except ValueError:
                return None
    return None


def network_request_hosts(arguments: Mapping[str, Any]) -> Tuple[List[str], List[str]]:
    """Validate a network-access request's hosts: exact host names only — no
    wildcards, no addresses — at most NETWORK_ACCESS_MAX_HOSTS. Returns
    (good, rejected)."""
    raw = (arguments or {}).get("hosts")
    items = [raw] if isinstance(raw, str) else list(raw or []) if isinstance(raw, (list, tuple)) else []
    good: List[str] = []
    bad: List[str] = []
    for item in items:
        text = str(item or "").strip()
        if not text or len(good) >= NETWORK_ACCESS_MAX_HOSTS:
            bad.append(text[:80])
            continue
        name = text.rsplit(":", 1)[0].lower()
        if name.startswith("*.") or name.replace(".", "").isdigit() or "/" in name or " " in name:
            bad.append(text[:80])
            continue
        good.append(text)
    return good, bad


class BotPreGate:
    """Advisory tool-intent classifier for Bot cognition.

    Pure judgment: the engine never executes, never mutates, never persists a
    grant. Session/run "grants" are ephemeral recommendations kept in memory and
    cleared at run end; durable grants and the actual approval decision live in
    CAPT. The gate stack order is the safety property: self-protection ->
    read-only -> persistent-authority floor -> path scoping -> deferred
    execution -> egress wall -> allowlists -> ask.
    """

    def __init__(self, workspace_root: str,
                 writable_roots: Optional[List[str]] = None,
                 mode: Mode = Mode.INTERACTIVE,
                 allowed_commands: Optional[List[str]] = None,
                 allowed_domains: Optional[List[str]] = None,
                 auto_allow_tools: Optional[List[str]] = None,
                 protected_paths: Optional[List[str]] = None,
                 risk_overrides: Optional[RiskOverrides] = None) -> None:
        self.workspace_root = workspace_root
        self.writable_roots = writable_roots or [workspace_root]
        self.mode = mode
        self.allowed_commands = allowed_commands or []
        self.allowed_domains = {d.lower() for d in (allowed_domains or [])}
        self.auto_allow_tools = set(auto_allow_tools or [])
        self.protected_paths = set(protected_paths or [])
        self.risk_overrides = risk_overrides
        self.session_allow_tools: set = set()
        self.session_allow_commands: set = set()
        self.run_allow_tools: set = set()
        self.run_allow_commands: set = set()
        self.standing_rules: Dict[str, set] = {}  # tool -> exact targets (external only)

    # -- recommendation recording (ephemeral; CAPT records the real outcome) ----
    def recommend_tool_for_session(self, tool_name: str) -> None:
        self.session_allow_tools.add(tool_name)

    def recommend_tool_for_run(self, tool_name: str) -> None:
        self.run_allow_tools.add(tool_name)

    def recommend_command_for_run(self, command: str) -> None:
        self.run_allow_commands.add(command)

    def add_standing_rule(self, tool_name: str, target: str) -> None:
        """tool -> exact target binding, external-risk tools only, additive over mode."""
        self.standing_rules.setdefault(tool_name, set()).add(target)

    def end_run(self) -> None:
        self.run_allow_tools.clear()
        self.run_allow_commands.clear()

    # -- evaluation -------------------------------------------------------------
    def _under_writable_root(self, path: str) -> bool:
        resolved = str(Path(self.workspace_root, path).resolve())
        roots = [str(Path(r).resolve()) for r in self.writable_roots]
        return any(resolved == r or resolved.startswith(r + "/") for r in roots)

    def evaluate(self, tool_name: str, arguments: Mapping[str, Any],
                 metadata: Optional[Mapping[str, Any]] = None) -> Decision:
        risk = classify(tool_name, metadata, self.risk_overrides)

        # 1. Self-protection floor: the Bot's own config is a refusal, not an ask.
        if tool_name in WRITE_TOOLS:
            paths, _ = write_paths(tool_name, arguments)
            if any(p in self.protected_paths for p in paths):
                return Decision(False, "protected bot configuration", False)

        # 2. Read-only modes deny all consequential calls outright.
        if self.mode in (Mode.DISCUSS, Mode.PLAN) and is_consequential(risk):
            return Decision(False, "read-only mode", False)

        # 3. Persistent-authority tools: always human. Effect outlives the session.
        if tool_name in PERSISTENT_AUTHORITY_TOOLS:
            return Decision(False, "persistent authority tool", True, human_only=True)

        # 3b. Network-access requests are egress asks in their own right: the
        # request itself names what the sandbox would open. Always human.
        if tool_name == NETWORK_ACCESS_TOOL:
            good, bad = network_request_hosts(arguments)
            if bad or not good:
                return Decision(False, "invalid network request", False)
            return Decision(False, "network access request", True, human_only=True,
                            network_hosts=tuple(good))

        # 4. Write path scoping — every write path must land under a writable
        #    root; unlocatable paths fail closed to a human ask.
        if risk is RiskClass.WRITE_LOCAL:
            paths, located = write_paths(tool_name, arguments)
            if not located:
                return Decision(False, "write paths not locatable", True, human_only=True)
            if not paths or not all(self._under_writable_root(p) for p in paths):
                return Decision(False, "write outside writable roots", True, human_only=True)
            if any(_is_deferred_execution_path(p) for p in paths):
                return Decision(False, "deferred-execution file", True, human_only=True)
            return Decision(True, "write within writable roots")

        # 5. Command gating.
        if risk is RiskClass.EXEC:
            command = str(arguments.get("command", ""))
            ok, why = _command_allowed(command, self.allowed_commands)
            if not ok:
                return Decision(False, why or "command not covered by prefix rules", True)
            if command in self.session_allow_commands or command in self.run_allow_commands:
                return Decision(True, "session/run command grant", rule="session-grant")
            return Decision(True, "prefix-allowed command")

        # 6. Egress wall.
        if risk is RiskClass.EGRESS:
            host = _egress_host(arguments)
            if host and self.allowed_domains:
                bare = host[4:] if host.startswith("www.") else host
                if host not in self.allowed_domains and bare not in self.allowed_domains:
                    return Decision(False, "domain not allowlisted", True, site=host)
            return Decision(True, "egress within policy")

        # 7. External tools: standing rules bind tool -> exact target.
        if risk is RiskClass.EXTERNAL:
            targets = self.standing_rules.get(tool_name, set())
            target = str(arguments.get("target", arguments.get("url", "")))
            if targets and target in targets:
                return Decision(True, "standing rule", rule="standing-rule")
            return Decision(False, "external side effects", True, human_only=True)

        # 8. Reads and leftovers: auto-allow tools, session/run grants, else low-risk forward.
        if (tool_name in self.auto_allow_tools or tool_name in self.session_allow_tools
                or tool_name in self.run_allow_tools):
            return Decision(True, "allowlisted tool", rule="allowlist")
        if not is_consequential(risk):
            return Decision(True, "low risk")
        return Decision(False, "needs review", True)
