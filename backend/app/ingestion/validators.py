import ipaddress
import re
from dataclasses import dataclass
from urllib.parse import urlsplit

from app.ingestion.errors import IngestionError

_OWNER_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$")
_REPO_RE = re.compile(r"^[A-Za-z0-9._-]{1,100}$")
_BRANCH_RE = re.compile(r"^[A-Za-z0-9._/-]{1,200}$")
_DRIVE_RE = re.compile(r"^[A-Za-z]:")


@dataclass(frozen=True)
class ParsedGitHubRepo:
    normalized_url: str
    owner: str
    repo_name: str
    branch: str | None


def validate_github_url(raw_url: str, branch: str | None = None) -> ParsedGitHubRepo:
    """Strictly validate a public HTTPS GitHub repository URL and optional branch."""
    url = raw_url.strip()
    if not url or len(url) > 500:
        raise IngestionError("invalid_github_url", "Repository URL is required and must be under 500 characters.")

    parts = urlsplit(url)
    if parts.scheme.lower() != "https":
        raise IngestionError("unsupported_scheme", "Only HTTPS GitHub repository URLs are supported.")

    if parts.username is not None or parts.password is not None:
        raise IngestionError("embedded_credentials", "Repository URLs must not contain embedded credentials.")

    host = (parts.hostname or "").lower()
    if not host:
        raise IngestionError("invalid_github_url", "Repository URL must include a valid hostname.")

    # Reject localhost or literal IP addresses explicitly (SSRF defense)
    if host == "localhost" or host.endswith(".localhost"):
        raise IngestionError("unsupported_host", "Localhost repository URLs are not allowed.")
    try:
        ipaddress.ip_address(host)
        raise IngestionError("unsupported_host", "IP address URLs are not allowed.")
    except ValueError:
        pass

    if host != "github.com":
        raise IngestionError("unsupported_host", "Only public github.com repositories are supported in Phase 2.")

    if parts.port is not None and parts.port != 443:
        raise IngestionError("unsupported_port", "Only standard HTTPS port 443 is allowed.")

    if parts.query or parts.fragment:
        raise IngestionError("invalid_github_url", "Repository URL must not contain query strings or fragments.")

    segments = [seg for seg in parts.path.split("/") if seg]
    if len(segments) != 2:
        raise IngestionError(
            "invalid_github_url",
            "Repository URL must match https://github.com/<owner>/<repository>.",
        )

    owner, repo = segments[0], segments[1]
    if repo.endswith(".git"):
        repo = repo[:-4]

    if not _OWNER_RE.match(owner) or not _REPO_RE.match(repo) or repo in {".", ".."}:
        raise IngestionError("invalid_repo_name", "Repository owner or name contains invalid characters.")

    clean_branch = validate_branch_name(branch)
    normalized = f"https://github.com/{owner}/{repo}.git"
    return ParsedGitHubRepo(
        normalized_url=normalized,
        owner=owner,
        repo_name=repo,
        branch=clean_branch,
    )


def validate_branch_name(branch: str | None) -> str | None:
    if branch is None:
        return None
    cleaned = branch.strip()
    if not cleaned:
        return None
    if cleaned.startswith("-") or ".." in cleaned or "//" in cleaned or cleaned.endswith(".lock"):
        raise IngestionError("invalid_branch", "Branch or reference name is invalid.")
    if not _BRANCH_RE.match(cleaned):
        raise IngestionError("invalid_branch", "Branch or reference name contains unsupported characters.")
    return cleaned


def normalize_archive_path(raw_path: str) -> str:
    """Normalize a ZIP entry path and reject traversal, absolute paths, and drive letters."""
    path = raw_path.replace("\\", "/")
    if "\x00" in path:
        raise IngestionError("unsafe_archive_path", "Archive contains a null-byte path.")
    if path.startswith("/") or _DRIVE_RE.match(path):
        raise IngestionError("path_traversal", "Archive contains an absolute or drive-letter path.")

    # Strip trailing slash only to validate directory components cleanly
    parts = [p for p in path.split("/") if p not in {"", "."}]
    if any(p == ".." for p in parts):
        raise IngestionError("path_traversal", "Archive contains a path traversal entry ('..').")
    if not parts:
        raise IngestionError("unsafe_archive_path", "Archive contains an empty path entry.")
    return "/".join(parts)
