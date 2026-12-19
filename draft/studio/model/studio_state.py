from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from .api import MenuAction, StudioTool
from .project_node import ProjectNode

@dataclass(slots=True)
class LogEntry:
    """Single diagnostic message displayed in the studio bottom console."""

    timestamp: str
    level: str
    message: str

    @classmethod
    def create(cls, message: str, level: str = 'info') -> LogEntry:
        """Create a timestamped log record."""
        ts = datetime.now().strftime('%H:%M:%S')
        return cls(timestamp=ts, level=level.lower(), message=str(message))

@dataclass
class StudioState:
    """Pure state container for Igrodelika Studio independent of UI widgets."""

    project_dir: Path | None = None
    tree_roots: list[ProjectNode] = field(default_factory=list)
    expanded_paths: set[Path] = field(default_factory=set)
    selected_path: Path | None = None
    search_query: str = ''

    tools: dict[str, StudioTool] = field(default_factory=dict)
    active_tool_id: str | None = None
    menu_actions: list[MenuAction] = field(default_factory=list)

    logs: list[LogEntry] = field(default_factory=list)
    max_logs: int = 300

    # Состояние видимости панелей рабочей области
    browser_visible: bool = True
    inspector_visible: bool = True
    bottom_visible: bool = True

    @property
    def active_tool(self) -> StudioTool | None:
        """Return currently selected ``StudioTool`` instance or ``None``."""
        if self.active_tool_id is None:
            return None
        return self.tools.get(self.active_tool_id)

    def ordered_tools(self) -> list[StudioTool]:
        """Return registered tools sorted by display ``order`` and ``title``."""
        return sorted(self.tools.values(), key=lambda t: (t.order, t.title.lower()))

    def find_tool_for_extension(self, ext: str) -> StudioTool | None:
        """Find the highest-priority registered tool supporting file suffix ``ext``."""
        norm = ext.lower()
        if not norm:
            return None
        for tool in self.ordered_tools():
            if norm in (e.lower() for e in tool.file_extensions):
                return tool
        return None

    def append_log(self, message: str, level: str = 'info') -> LogEntry:
        """Record a new log message and trim history if ``max_logs`` is exceeded."""
        entry = LogEntry.create(message, level=level)
        self.logs.append(entry)
        if len(self.logs) > self.max_logs:
            del self.logs[: len(self.logs) - self.max_logs]
        return entry
