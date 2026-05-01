"""
LocalPilot — Git Diff Context Extractor

Extracts recent git history to provide the LLM with awareness of recent
code changes, helping it generate suggestions consistent with the
developer's current work session.
"""
from __future__ import annotations

import logging
from pathlib import Path

logger = logging.getLogger(__name__)


def get_recent_diff(workspace_path: str, n_commits: int = 5) -> str:
    """Return a formatted string of recent git diffs (last N commits).

    Args:
        workspace_path: Root of the git repository.
        n_commits:      Number of recent commits to include.

    Returns:
        Formatted diff string, or empty string if no git repo found.
    """
    try:
        import git  # gitpython
    except ImportError:
        logger.warning("gitpython not installed — git context unavailable")
        return ""

    try:
        repo = git.Repo(workspace_path, search_parent_directories=True)
    except git.InvalidGitRepositoryError:
        logger.debug("No git repo found at %s — skipping git context", workspace_path)
        return ""
    except Exception as e:  # noqa: BLE001
        logger.warning("Git error: %s", e)
        return ""

    try:
        commits = list(repo.iter_commits("HEAD", max_count=n_commits))
        if not commits:
            return ""

        parts: list[str] = ["## Recent Git Changes\n"]
        for commit in commits:
            # Include commit message summary
            parts.append(f"### {commit.hexsha[:8]} — {commit.summary}")
            # Get diff relative to previous commit
            try:
                parent = commit.parents[0] if commit.parents else None
                if parent:
                    diffs = parent.diff(commit, create_patch=True)
                    for diff_item in diffs:
                        # Only include Python files
                        if diff_item.a_path and not diff_item.a_path.endswith(".py"):
                            continue
                        if diff_item.b_path and not diff_item.b_path.endswith(".py"):
                            continue
                        try:
                            patch = diff_item.diff.decode("utf-8", errors="replace")
                        except Exception:  # noqa: BLE001
                            continue
                        # Cap per-file diff at 500 chars to keep context lean
                        if len(patch) > 500:
                            patch = patch[:500] + "\n... (truncated)"
                        file_name = diff_item.b_path or diff_item.a_path
                        parts.append(f"```diff\n# {file_name}\n{patch}\n```")
            except Exception as e:  # noqa: BLE001
                logger.debug("Diff error for commit %s: %s", commit.hexsha, e)

        return "\n".join(parts)

    except Exception as e:  # noqa: BLE001
        logger.warning("Failed to extract git diff: %s", e)
        return ""
