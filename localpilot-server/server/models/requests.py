"""
Pydantic request schemas for all LocalPilot API endpoints.
"""
from __future__ import annotations
from pydantic import BaseModel, Field


class CompleteRequest(BaseModel):
    """Request body for POST /v1/complete (inline code completion)."""
    file_path: str = Field(..., description="Absolute path to the file being edited.")
    prefix: str = Field(..., description="Code before the cursor (FIM prefix).")
    suffix: str = Field(default="", description="Code after the cursor (FIM suffix).")
    language: str = Field(default="python", description="Programming language of the file.")
    workspace_path: str = Field(..., description="Root path of the workspace being indexed.")
    max_tokens: int | None = Field(default=None, description="Override max completion tokens.")


class ExplainRequest(BaseModel):
    """Request body for POST /v1/explain."""
    code: str = Field(..., description="The code snippet to explain.")
    file_path: str = Field(default="")
    workspace_path: str = Field(default="")
    language: str = Field(default="python")


class GenerateTestsRequest(BaseModel):
    """Request body for POST /v1/generate-tests."""
    code: str = Field(..., description="The function or class to generate tests for.")
    file_path: str = Field(default="")
    workspace_path: str = Field(default="")
    test_framework: str = Field(default="pytest")
    language: str = Field(default="python")


class RefactorRequest(BaseModel):
    """Request body for POST /v1/refactor."""
    code: str = Field(..., description="The code to refactor.")
    instruction: str = Field(..., description="Natural language refactoring instruction.")
    file_path: str = Field(default="")
    workspace_path: str = Field(default="")
    language: str = Field(default="python")


class FixBugRequest(BaseModel):
    """Request body for POST /v1/fix — fix bugs in code, optionally with error message."""
    code: str = Field(..., description="The code containing the bug.")
    error: str = Field(default="", description="Error message or stack trace (optional but improves results).")
    file_path: str = Field(default="")
    workspace_path: str = Field(default="")
    language: str = Field(default="python")


class DocstringRequest(BaseModel):
    """Request body for POST /v1/docstring — generate docstrings."""
    code: str = Field(..., description="The function or class to document.")
    style: str = Field(default="google", description="Docstring style: google, numpy, sphinx.")
    file_path: str = Field(default="")
    language: str = Field(default="python")


class ReviewRequest(BaseModel):
    """Request body for POST /v1/review — code review."""
    code: str = Field(..., description="The code to review.")
    focus: str = Field(default="", description="Optional focus area: security, performance, style.")
    file_path: str = Field(default="")
    workspace_path: str = Field(default="")
    language: str = Field(default="python")


class CommitMessageRequest(BaseModel):
    """Request body for POST /v1/commit-message — generate git commit message."""
    diff: str = Field(..., description="Git diff output (from git diff --staged).")
    workspace_path: str = Field(default="")


class AddTypesRequest(BaseModel):
    """Request body for POST /v1/add-types — add type hints to code."""
    code: str = Field(..., description="The code to add type hints to.")
    file_path: str = Field(default="")
    language: str = Field(default="python")


class FindIssuesRequest(BaseModel):
    """Request body for POST /v1/find-issues — find bugs without fixing them."""
    code: str = Field(..., description="The code to analyze for issues.")
    file_path: str = Field(default="")
    language: str = Field(default="python")


class IndexRequest(BaseModel):
    """Request body for POST /v1/index (full workspace index)."""
    workspace_path: str = Field(..., description="Absolute path to the workspace root.")
    force: bool = Field(default=False, description="Force full re-index even if already indexed.")


class IndexFileRequest(BaseModel):
    """Request body for POST /v1/index/file (incremental file re-index)."""
    file_path: str = Field(..., description="Absolute path to the file to re-index.")
    workspace_path: str = Field(..., description="Workspace root path.")
