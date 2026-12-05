#!/usr/bin/env python3
"""
Dify MCP Server — DSL import/export for CI/CD automation.

Wraps Dify Console API as MCP tools so AI agents and CI pipelines
can programmatically manage Dify workflow apps.

Tools:
    dify_list_apps      — List all apps on the Dify instance
    dify_import_dsl     — Import a DSL YAML to create/update an app
    dify_export_dsl     — Export an app's DSL as YAML
    dify_delete_app     — Delete an app by ID

Environment:
    DIFY_HOST       — Dify base URL (e.g., http://localhost:3000)
    DIFY_API_KEY    — Console API key (Bearer token)
"""

import os
import sys
import json
import tempfile
from pathlib import Path
from typing import Optional

from mcp.server.fastmcp import FastMCP

# Add project root to path so dify_client is importable
sys.path.insert(0, str(Path(__file__).parent))
from dify_client import DifyClient

mcp = FastMCP("dify-mcp")


def _get_client() -> DifyClient:
    """Create a DifyClient from environment variables."""
    return DifyClient(
        host=os.getenv("DIFY_HOST"),
        api_key=os.getenv("DIFY_API_KEY"),
    )


# ── Tools ─────────────────────────────────────────────────────


@mcp.tool()
def dify_list_apps(page: int = 1, page_size: int = 30) -> str:
    """List all apps on the Dify instance.

    Returns app ID, name, mode, and status for each app.
    Use this to find the app_id for import/export operations.

    Args:
        page: Page number (default 1).
        page_size: Apps per page (default 30).

    Returns:
        JSON string with app list.
    """
    client = _get_client()
    result = client.list_apps(page=page, page_size=page_size)
    apps = result.get("data", [])
    summary = [
        {
            "id": a.get("id"),
            "name": a.get("name"),
            "mode": a.get("mode"),
            "status": a.get("status"),
        }
        for a in apps
    ]
    return json.dumps(
        {"total": result.get("total", len(summary)), "apps": summary},
        ensure_ascii=False,
        indent=2,
    )


@mcp.tool()
def dify_import_dsl(dsl_yaml: str, name: Optional[str] = None) -> str:
    """Import a Dify DSL YAML to create a new app.

    The DSL YAML must follow Dify 1.20.0 format (version: "0.3").
    This creates a new app; to update an existing app, use dify_update_dsl.

    Args:
        dsl_yaml: Full DSL YAML content as a string.
        name: Optional app name override (uses DSL's name field by default).

    Returns:
        JSON string with app_id and app_name on success.
    """
    client = _get_client()
    result = client.import_dsl(dsl_yaml=dsl_yaml, name=name)
    return json.dumps(result, ensure_ascii=False, indent=2)


@mcp.tool()
def dify_import_from_file(file_path: str, name: Optional[str] = None) -> str:
    """Import a Dify DSL YAML from a file path.

    Convenience tool for CI/CD pipelines that have DSL files on disk.

    Args:
        file_path: Absolute or relative path to the DSL YAML file.
        name: Optional app name override.

    Returns:
        JSON string with app_id and app_name on success.
    """
    path = Path(file_path)
    if not path.exists():
        return json.dumps({"error": f"File not found: {file_path}"})
    dsl_yaml = path.read_text(encoding="utf-8")
    client = _get_client()
    result = client.import_dsl(dsl_yaml=dsl_yaml, name=name)
    return json.dumps(result, ensure_ascii=False, indent=2)


@mcp.tool()
def dify_export_dsl(app_id: str) -> str:
    """Export an app's DSL as a YAML string.

    Use this to backup an app's workflow before making changes,
    or to sync DSL from Dify back to version control.

    Args:
        app_id: The app ID to export.

    Returns:
        The DSL YAML content as a string.
    """
    client = _get_client()
    yaml_content = client.export_dsl(app_id=app_id)
    return yaml_content


@mcp.tool()
def dify_update_dsl(app_id: str, dsl_yaml: str) -> str:
    """Update an existing app's workflow DSL.

    Re-imports the DSL to update the workflow graph of an existing app.
    The app_id must reference an existing app.

    Args:
        app_id: Target app ID to update.
        dsl_yaml: New DSL YAML content.

    Returns:
        JSON string with update result.
    """
    client = _get_client()
    result = client.update_workflow_dsl(app_id=app_id, dsl_yaml=dsl_yaml)
    return json.dumps(result, ensure_ascii=False, indent=2)


@mcp.tool()
def dify_delete_app(app_id: str) -> str:
    """Delete an app by ID.

    This permanently removes the app and its workflow.
    Use with caution — this cannot be undone.

    Args:
        app_id: The app ID to delete.

    Returns:
        JSON string with deletion result.
    """
    client = _get_client()
    result = client.delete_app(app_id=app_id)
    return json.dumps({"deleted": app_id, "result": result}, ensure_ascii=False, indent=2)


# ── Entry Point ───────────────────────────────────────────────


if __name__ == "__main__":
    mcp.run()
