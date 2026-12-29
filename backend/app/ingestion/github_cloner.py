import os
import subprocess
from pathlib import Path

from app.ingestion.errors import IngestionError
from app.ingestion.validators import ParsedGitHubRepo


def clone_public_github_repo(
    repo: ParsedGitHubRepo,
    dest_dir: Path,
    *,
    timeout_seconds: int = 180,
) -> tuple[str, str]:
    """Shallow-clone a public GitHub repo safely without executing hooks or submodules.

    Returns (resolved_branch, commit_sha).
    """
    env = {
        "PATH": os.environ.get("PATH", ""),
        "HOME": os.environ.get("HOME", "/tmp"),
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_LFS_SKIP_SMUDGE": "1",
        "GIT_CONFIG_NOSYSTEM": "1",
    }

    cmd = [
        "git",
        "-c", "core.hooksPath=/dev/null",
        "-c", "core.symlinks=false",
        "-c", "protocol.allow=never",
        "-c", "protocol.https.allow=always",
        "clone",
        "--depth", "1",
        "--single-branch",
        "--no-tags",
        "--no-recurse-submodules",
    ]
    if repo.branch:
        cmd.extend(["--branch", repo.branch])
    cmd.extend(["--", repo.normalized_url, str(dest_dir)])

    try:
        proc = subprocess.run(
            cmd,
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            shell=False,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise IngestionError("clone_timeout", "GitHub repository clone timed out.", retryable=True) from exc
    except FileNotFoundError as exc:
        raise IngestionError("git_unavailable", "Git binary is not available on the worker.") from exc

    if proc.returncode != 0:
        stderr = (proc.stderr or "").lower()
        if "not found" in stderr or "repository not found" in stderr:
            raise IngestionError("repo_not_found", "Repository not found or is private.")
        if "could not read username" in stderr or "authentication failed" in stderr:
            raise IngestionError("private_repo", "Private repositories are not supported in Phase 2.")
        if "remote branch" in stderr and "not found" in stderr:
            raise IngestionError("branch_not_found", "Requested branch was not found in the repository.")
        if "rate limit" in stderr or "429" in stderr:
            raise IngestionError("github_rate_limited", "GitHub rate limit reached. Try again later.", retryable=True)
        if "could not resolve host" in stderr or "connection timed out" in stderr or "failed to connect" in stderr:
            raise IngestionError("network_error", "Network error while contacting GitHub.", retryable=True)
        raise IngestionError("clone_failed", "Failed to clone GitHub repository.")

    # Resolve exact HEAD commit SHA
    sha_proc = subprocess.run(
        ["git", "-C", str(dest_dir), "rev-parse", "HEAD"],
        env=env,
        capture_output=True,
        text=True,
        timeout=10,
        shell=False,
        check=False,
    )
    commit_sha = sha_proc.stdout.strip() if sha_proc.returncode == 0 else ""
    if not commit_sha:
        raise IngestionError("empty_repository", "Repository appears to be empty (no commits found).")

    # Resolve branch name if not explicitly provided
    branch = repo.branch
    if not branch:
        br_proc = subprocess.run(
            ["git", "-C", str(dest_dir), "rev-parse", "--abbrev-ref", "HEAD"],
            env=env,
            capture_output=True,
            text=True,
            timeout=10,
            shell=False,
            check=False,
        )
        branch = br_proc.stdout.strip() if br_proc.returncode == 0 else "main"

    return branch, commit_sha
