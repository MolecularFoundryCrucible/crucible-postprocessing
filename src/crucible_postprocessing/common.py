import math
import zipfile
from pathlib import Path


def scientific_metadata(record: dict) -> dict:
    """A record's scientific metadata, unwrapped when the API nests it under its own key."""
    raw = record.get("scientific_metadata") or {}
    if isinstance(raw, dict) and isinstance(raw.get("scientific_metadata"), dict):
        return raw["scientific_metadata"]
    return raw


def project_mfid(record: dict) -> str | None:
    return (record.get("project") or {}).get("unique_id")


def instrument_mfid(record: dict) -> str | None:
    return (record.get("instrument") or {}).get("unique_id")


def owner_ref(record: dict) -> str | None:
    owner = record.get("owner")
    return owner.get("unique_id") if isinstance(owner, dict) else owner or None


def sanitize_metadata(obj):
    """Metadata safe for JSON: NaN and infinities become None, bytes become text."""
    if isinstance(obj, dict):
        return {k: sanitize_metadata(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [sanitize_metadata(v) for v in obj]
    if isinstance(obj, float) and (math.isnan(obj) or math.isinf(obj)):
        return None
    if isinstance(obj, bytes):
        return obj.decode("utf-8", errors="replace")
    return obj


def extract_zip(zip_path: Path, dest: Path, descend: bool = True) -> Path:
    """Extract `zip_path` into `dest` and return the folder holding its contents.

    With `descend`, that is a top folder named after the archive, or the only
    folder when the archive's root holds no text files.
    """
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as archive:
        archive.extractall(dest)
    if not descend:
        return dest

    named = dest / Path(zip_path).stem
    if named.is_dir():
        return named
    entries = [p for p in dest.iterdir() if not p.name.startswith(".") and p.name != "__MACOSX"]
    folders = [p for p in entries if p.is_dir()]
    if len(folders) == 1 and not any(p.is_file() and p.suffix == ".txt" for p in entries):
        return folders[0]
    return dest

