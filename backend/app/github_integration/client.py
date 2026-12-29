"""Reusable least-privilege GitHub REST API client (never logs tokens or private keys)."""

from __future__ import annotations

import httpx


class GitHubAPIError(Exception):
    def __init__(self, status_code: int, message: str, *, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.retry_after = retry_after


class GitHubAPIClient:
    """Bounded HTTPX client for GitHub App installation operations."""

    def __init__(
        self,
        installation_token: str,
        *,
        base_url: str = "https://api.github.com",
        timeout_seconds: float = 15.0,
        client: httpx.Client | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._headers = {
            "Authorization": f"Bearer {installation_token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        self._timeout = timeout_seconds
        self._client = client

    def _request(self, method: str, path: str, *, params: dict | None = None, json: dict | None = None) -> httpx.Response:
        url = f"{self._base_url}/{path.lstrip('/')}"
        if self._client is not None:
            resp = self._client.request(method, url, headers=self._headers, params=params, json=json, timeout=self._timeout)
        else:
            with httpx.Client(timeout=self._timeout) as c:
                resp = c.request(method, url, headers=self._headers, params=params, json=json)

        if resp.status_code == 429 or (resp.status_code == 403 and resp.headers.get("X-RateLimit-Remaining") == "0"):
            ra = resp.headers.get("Retry-After")
            raise GitHubAPIError(
                resp.status_code,
                "GitHub API rate limit exceeded.",
                retry_after=float(ra) if ra and ra.isdigit() else None,
            )
        if resp.status_code in {401, 403, 404}:
            raise GitHubAPIError(resp.status_code, f"GitHub API returned HTTP {resp.status_code}.")
        if resp.status_code >= 400:
            raise GitHubAPIError(resp.status_code, f"GitHub API error HTTP {resp.status_code}.")
        return resp

    def list_pr_files(self, repo_full_name: str, pr_number: int, *, per_page: int = 100, max_pages: int = 3) -> list[dict]:
        all_files: list[dict] = []
        for page in range(1, max_pages + 1):
            resp = self._request(
                "GET",
                f"/repos/{repo_full_name}/pulls/{pr_number}/files",
                params={"per_page": per_page, "page": page},
            )
            batch = resp.json()
            if not isinstance(batch, list) or not batch:
                break
            all_files.extend(batch)
            if len(batch) < per_page:
                break
        return all_files

    def create_check_run(self, repo_full_name: str, payload: dict) -> dict:
        resp = self._request("POST", f"/repos/{repo_full_name}/check-runs", json=payload)
        return resp.json()

    def create_pull_request_review(self, repo_full_name: str, pr_number: int, payload: dict) -> dict:
        resp = self._request("POST", f"/repos/{repo_full_name}/pulls/{pr_number}/reviews", json=payload)
        return resp.json()
