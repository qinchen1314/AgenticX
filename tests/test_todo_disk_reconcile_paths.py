"""Regression tests for todo completion using actual workspace write results."""

from pathlib import Path

import pytest

from agenticx.cli.agent_tools import dispatch_tool_async
from agenticx.cli.studio import StudioSession
from agenticx.runtime.confirm import AutoApproveConfirmGate
from agenticx.runtime.todo_disk_reconcile import reconcile_todos_with_disk


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("requested", "written", "completed"),
    [
        ("docs/report.md", "archive/report.md", False),
        ("docs/report.md", "old-docs/report.md", False),
        ("report.md", "report.md.bak", False),
        ("docs/report.md", "docs/report.md", True),
        ("report.md", "docs/report.md", True),
        ("src/view.tsx", "src/view.tsx", True),
        ("src/view.jsx", "src/view.jsx", True),
        ("src/view.tsx", "src/view.ts", False),
        ("./docs/report.md", "docs/report.md", True),
    ],
)
async def test_reconcile_uses_matching_path_components(
    tmp_path: Path, requested: str, written: str, completed: bool
) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    session = StudioSession(workspace_dir=str(workspace), session_id="todo-paths")
    session.taskspaces = [
        {"id": "default", "label": "workspace", "path": str(workspace)}
    ]
    gate = AutoApproveConfirmGate()
    todo_result = await dispatch_tool_async(
        "todo_write",
        {"items": [{"content": f"Update {requested}", "status": "in_progress"}]},
        session,
        confirm_gate=gate,
    )
    assert session.todo_manager.items[0].status == "in_progress", todo_result
    session.chat_history.append(
        {"role": "tool", "tool_name": "todo_write", "content": todo_result}
    )
    target = workspace / written
    write_result = await dispatch_tool_async(
        "file_write",
        {"path": str(target), "content": "new content"},
        session,
        confirm_gate=gate,
    )
    assert write_result.startswith("OK: wrote "), write_result
    assert target.read_text(encoding="utf-8") == "new content"
    session.chat_history.append(
        {"role": "tool", "tool_name": "file_write", "content": write_result}
    )

    notice = reconcile_todos_with_disk(session)

    assert session.todo_manager.items[0].status == (
        "completed" if completed else "in_progress"
    )
    assert bool(notice) is completed


@pytest.mark.parametrize(
    ("requested", "written", "expected"),
    [
        ("/work/docs/report.md", "/other/work/docs/report.md", False),
        ("/work/docs/report.md", "/work/docs/report.md", True),
        (r"C:\work\docs\report.md", r"D:\work\docs\report.md", False),
        (r"C:\work\docs\report.md", r"C:\work\docs\report.md", True),
        (r"docs\report.md", r"C:\work\archive\report.md", False),
        (r"docs\report.md", r"C:\work\docs\report.md", True),
    ],
)
def test_absolute_and_windows_style_paths(
    requested: str, written: str, expected: bool
) -> None:
    from agenticx.runtime.todo_disk_reconcile import in_progress_item_has_disk_evidence

    assert in_progress_item_has_disk_evidence(f"Update {requested}", {written}) is expected
