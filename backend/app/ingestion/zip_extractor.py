import shutil
import stat
import uuid
import zipfile
from pathlib import Path

from app.ingestion.errors import IngestionError
from app.ingestion.validators import normalize_archive_path

CHUNK_SIZE = 64 * 1024


def _is_symlink_entry(info: zipfile.ZipInfo) -> bool:
    mode = (info.external_attr >> 16) & 0xFFFF
    return stat.S_ISLNK(mode)


def safe_extract_zip(
    zip_path: Path,
    dest_dir: Path,
    *,
    max_files: int,
    max_total_bytes: int,
    max_single_file_bytes: int,
    max_compression_ratio: int,
) -> Path:
    """Safely extract a ZIP archive without ever calling extractall()."""
    if not zipfile.is_zipfile(zip_path):
        raise IngestionError("corrupted_zip", "Uploaded file is not a valid ZIP archive.")

    dest_resolved = dest_dir.resolve()
    dest_resolved.mkdir(parents=True, exist_ok=True)

    seen_paths: set[str] = set()
    extracted_files = 0
    total_written = 0

    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            infos = zf.infolist()
            if not infos:
                raise IngestionError("empty_zip", "Uploaded ZIP archive is empty.")

            # Validate every entry before extracting anything
            file_entries: list[tuple[zipfile.ZipInfo, str]] = []
            for info in infos:
                if _is_symlink_entry(info):
                    raise IngestionError("symlink_rejected", "Archive contains a forbidden symbolic link.")
                if info.flag_bits & 0x1:
                    raise IngestionError("encrypted_zip", "Encrypted ZIP archives are not supported.")

                if info.is_dir():
                    normalize_archive_path(info.filename)
                    continue

                rel = normalize_archive_path(info.filename)
                if rel in seen_paths:
                    raise IngestionError("duplicate_archive_path", f"Archive contains duplicate entry: {rel}")
                seen_paths.add(rel)

                if info.file_size > max_single_file_bytes:
                    raise IngestionError("file_too_large", f"Archive entry exceeds individual file size limit: {rel}")

                if info.compress_size > 0 and info.file_size > 1024 * 1024:
                    ratio = info.file_size / info.compress_size
                    if ratio > max_compression_ratio:
                        raise IngestionError("zip_bomb_detected", "Archive compression ratio exceeds safe threshold.")

                file_entries.append((info, rel))

            if not file_entries:
                raise IngestionError("empty_zip", "Uploaded ZIP archive contains no files.")
            if len(file_entries) > max_files:
                raise IngestionError("too_many_files", f"Archive exceeds maximum allowed file count ({max_files}).")

            # Stream each entry and enforce actual written byte counts
            for info, rel in file_entries:
                target = (dest_resolved / rel).resolve()
                if dest_resolved not in target.parents:
                    raise IngestionError("path_traversal", "Archive entry escaped target workspace.")

                target.parent.mkdir(parents=True, exist_ok=True)
                written_for_file = 0
                with zf.open(info, "r") as src, open(target, "wb") as dst:
                    while True:
                        chunk = src.read(CHUNK_SIZE)
                        if not chunk:
                            break
                        written_for_file += len(chunk)
                        total_written += len(chunk)
                        if written_for_file > max_single_file_bytes:
                            raise IngestionError("file_too_large", f"Extracted file exceeded size limit: {rel}")
                        if total_written > max_total_bytes:
                            raise IngestionError("repo_too_large", "Extracted repository exceeded maximum allowed size.")
                        dst.write(chunk)
                extracted_files += 1
    except zipfile.BadZipFile as exc:
        raise IngestionError("corrupted_zip", "Uploaded ZIP archive is corrupted or malformed.") from exc
    except IngestionError:
        raise
    except OSError as exc:
        raise IngestionError("extraction_failed", "Failed to extract archive safely.", retryable=True) from exc

    if extracted_files == 0:
        raise IngestionError("empty_zip", "No files were extracted from the archive.")

    # Normalize a single top-level wrapper folder (common in GitHub ZIP downloads)
    _flatten_single_top_dir(dest_resolved)
    return dest_resolved


def _flatten_single_top_dir(root: Path) -> None:
    entries = list(root.iterdir())
    if len(entries) != 1 or not entries[0].is_dir():
        return
    top = entries[0]
    if top.name == ".git":
        return
    temp_name = root / f".__flatten_{uuid.uuid4().hex}"
    top.rename(temp_name)
    for child in list(temp_name.iterdir()):
        shutil.move(str(child), str(root / child.name))
    shutil.rmtree(temp_name, ignore_errors=True)
