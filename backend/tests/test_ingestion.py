import io
import json
import zipfile
from pathlib import Path

import pytest

from app.ingestion.errors import IngestionError
from app.ingestion.file_filter import classify_exclusion
from app.ingestion.framework_detector import detect_frameworks
from app.ingestion.language_detector import compute_language_stats, detect_language
from app.ingestion.secret_detector import detect_sensitive_file
from app.ingestion.validators import normalize_archive_path, validate_github_url
from app.ingestion.zip_extractor import safe_extract_zip


def test_validate_github_url_valid():
    parsed = validate_github_url("https://github.com/octocat/hello-world", "main")
    assert parsed.owner == "octocat"
    assert parsed.repo_name == "hello-world"
    assert parsed.branch == "main"
    assert parsed.normalized_url == "https://github.com/octocat/hello-world.git"


@pytest.mark.parametrize(
    "bad_url",
    [
        "http://github.com/octocat/hello-world",
        "https://localhost/octocat/hello-world",
        "https://127.0.0.1/octocat/hello-world",
        "https://192.168.1.10/octocat/hello-world",
        "https://user:pass@github.com/octocat/hello-world",
        "https://gitlab.com/octocat/hello-world",
        "https://github.com/octocat/hello-world?foo=bar",
        "https://github.com/only-owner",
    ],
)
def test_validate_github_url_rejects_unsafe(bad_url: str):
    with pytest.raises(IngestionError):
        validate_github_url(bad_url)


def test_validate_github_branch_rejects_option_injection():
    with pytest.raises(IngestionError, match="invalid"):
        validate_github_url("https://github.com/octocat/hello-world", "--upload-pack=evil")


@pytest.mark.parametrize(
    "bad_path",
    [
        "../etc/passwd",
        "src/../../secret.txt",
        "/etc/shadow",
        "C:\\Windows\\System32\\cmd.exe",
        "file\x00.txt",
    ],
)
def test_normalize_archive_path_rejects_traversal(bad_path: str):
    with pytest.raises(IngestionError):
        normalize_archive_path(bad_path)


def test_safe_extract_zip_flattens_top_dir_and_rejects_bad_entries(tmp_path: Path):
    good_zip = tmp_path / "good.zip"
    with zipfile.ZipFile(good_zip, "w") as zf:
        zf.writestr("repo-main/src/index.ts", "export const x = 1;\n")
        zf.writestr("repo-main/README.md", "# Demo\n")

    out = tmp_path / "out_good"
    safe_extract_zip(
        good_zip,
        out,
        max_files=100,
        max_total_bytes=1_000_000,
        max_single_file_bytes=500_000,
        max_compression_ratio=100,
    )
    assert (out / "src" / "index.ts").is_file()
    assert (out / "README.md").is_file()

    # Path traversal rejected
    evil_zip = tmp_path / "evil.zip"
    with zipfile.ZipFile(evil_zip, "w") as zf:
        zf.writestr("../escape.txt", "nope")
    with pytest.raises(IngestionError) as exc:
        safe_extract_zip(
            evil_zip,
            tmp_path / "out_evil",
            max_files=100,
            max_total_bytes=1_000_000,
            max_single_file_bytes=500_000,
            max_compression_ratio=100,
        )
    assert exc.value.code == "path_traversal"

    # Symlink entry rejected
    sym_zip = tmp_path / "sym.zip"
    with zipfile.ZipFile(sym_zip, "w") as zf:
        zi = zipfile.ZipInfo("link")
        zi.external_attr = (0o120777 << 16)
        zf.writestr(zi, "/etc/passwd")
    with pytest.raises(IngestionError) as exc2:
        safe_extract_zip(
            sym_zip,
            tmp_path / "out_sym",
            max_files=100,
            max_total_bytes=1_000_000,
            max_single_file_bytes=500_000,
            max_compression_ratio=100,
        )
    assert exc2.value.code == "symlink_rejected"


def test_safe_extract_zip_rejects_corrupt_and_oversized_entry_count(tmp_path: Path):
    corrupt = tmp_path / "corrupt.zip"
    corrupt.write_bytes(b"not a zip file")
    with pytest.raises(IngestionError) as exc:
        safe_extract_zip(
            corrupt, tmp_path / "o1", max_files=10, max_total_bytes=10_000,
            max_single_file_bytes=10_000, max_compression_ratio=100,
        )
    assert exc.value.code == "corrupted_zip"

    many = tmp_path / "many.zip"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for i in range(6):
            zf.writestr(f"f{i}.txt", "ok")
    many.write_bytes(buf.getvalue())
    with pytest.raises(IngestionError) as exc2:
        safe_extract_zip(
            many, tmp_path / "o2", max_files=5, max_total_bytes=10_000,
            max_single_file_bytes=10_000, max_compression_ratio=100,
        )
    assert exc2.value.code == "too_many_files"


def test_filter_languages_frameworks_and_secrets(tmp_path: Path):
    assert classify_exclusion("node_modules/pkg/index.js", 100)[0] is True
    assert classify_exclusion("tests/test_app.py", 100)[0] is False  # Tests preserved!

    assert detect_language("src/Main.java") == "Java"
    assert detect_language("app/page.tsx") == "TypeScript"

    stats = compute_language_stats([
        {"language": "TypeScript", "size_bytes": 300, "is_excluded": False},
        {"language": "Java", "size_bytes": 100, "is_excluded": False},
        {"language": "JavaScript", "size_bytes": 500, "is_excluded": True},
    ])
    assert stats[0]["language"] == "TypeScript"
    assert stats[0]["percentage"] == 75.0

    (tmp_path / "package.json").write_text(
        json.dumps({"dependencies": {"next": "15.0.0", "react": "19.0.0"}}),
        encoding="utf-8",
    )
    (tmp_path / "pom.xml").write_text("<dep>spring-boot-starter-web</dep>", encoding="utf-8")
    fws = detect_frameworks(tmp_path, ["package.json", "pom.xml"])
    names = {f["name"] for f in fws}
    assert {"Next.js", "React", "Node.js", "Maven", "Spring Boot"}.issubset(names)

    # Malformed manifest must not crash
    (tmp_path / "package.json").write_text("{broken json", encoding="utf-8")
    detect_frameworks(tmp_path, ["package.json"])

    assert detect_sensitive_file(".env")[0] is True
    assert detect_sensitive_file(".env.example")[0] is False
    assert detect_sensitive_file("config.py", "token = 'AKIA1234567890ABCDEF'")[0] is True
