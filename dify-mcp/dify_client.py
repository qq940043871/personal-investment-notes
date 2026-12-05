"""
Dify Console API client for DSL import/export.

Handles authentication, request building, and response parsing
for Dify's console API endpoints.
"""

import os
import requests
from typing import Optional


class DifyClient:
    """Client for Dify Console API (app management)."""

    def __init__(
        self,
        host: Optional[str] = None,
        api_key: Optional[str] = None,
    ):
        self.host = (host or os.getenv("DIFY_HOST", "")).rstrip("/")
        self.api_key = api_key or os.getenv("DIFY_API_KEY", "")
        if not self.host:
            raise ValueError("DIFY_HOST is required (set env var or pass argument)")
        if not self.api_key:
            raise ValueError("DIFY_API_KEY is required (set env var or pass argument)")
        self.session = requests.Session()
        self.session.headers.update({
            "Authorization": f"Bearer {self.api_key}",
        })

    def _url(self, path: str) -> str:
        return f"{self.host}/console/api{path}"

    # ── App CRUD ──────────────────────────────────────────────

    def list_apps(self, page: int = 1, page_size: int = 30) -> dict:
        """List all apps. Returns dict with 'data' (list) and 'total'."""
        resp = self.session.get(
            self._url("/apps"),
            params={"page": page, "page_size": page_size},
        )
        resp.raise_for_status()
        return resp.json()

    def get_app(self, app_id: str) -> dict:
        """Get a single app's details."""
        resp = self.session.get(self._url(f"/apps/{app_id}"))
        resp.raise_for_status()
        return resp.json()

    def delete_app(self, app_id: str) -> dict:
        """Delete an app by ID."""
        resp = self.session.delete(self._url(f"/apps/{app_id}"))
        resp.raise_for_status()
        return resp.json()

    # ── DSL Import / Export ───────────────────────────────────

    def import_dsl(self, dsl_yaml: str, name: Optional[str] = None) -> dict:
        """
        Import a DSL YAML string to create a new app.

        Args:
            dsl_yaml: The full DSL YAML content as a string.
            name: Optional override for the app name (extracted from DSL otherwise).

        Returns:
            dict with 'app_id' and 'app_name' on success.
        """
        files = {"file": ("workflow.yml", dsl_yaml.encode("utf-8"), "application/yaml")}
        data = {}
        if name:
            data["name"] = name

        resp = self.session.post(
            self._url("/apps/import"),
            files=files,
            data=data,
        )
        resp.raise_for_status()
        result = resp.json()

        # Dify returns the app object on success
        app_id = result.get("id") or result.get("app_id", "")
        app_name = result.get("name", name or "")
        return {"app_id": app_id, "app_name": app_name, "raw": result}

    def export_dsl(self, app_id: str) -> str:
        """
        Export an app's DSL as a YAML string.

        Args:
            app_id: The app ID to export.

        Returns:
            DSL YAML content as a string.
        """
        resp = self.session.get(self._url(f"/apps/{app_id}/export"))
        resp.raise_for_status()
        # Dify returns YAML as a file download
        return resp.text

    # ── Workflow DSL Update ───────────────────────────────────

    def update_workflow_dsl(self, app_id: str, dsl_yaml: str) -> dict:
        """
        Update an existing app's workflow DSL.

        This re-imports the DSL to update the workflow graph.
        Some Dify versions support this via the import endpoint with an app_id.

        Args:
            app_id: Target app ID.
            dsl_yaml: New DSL YAML content.

        Returns:
            dict with update result.
        """
        files = {"file": ("workflow.yml", dsl_yaml.encode("utf-8"), "application/yaml")}
        data = {"app_id": app_id}

        resp = self.session.post(
            self._url("/apps/import"),
            files=files,
            data=data,
        )
        resp.raise_for_status()
        return resp.json()
