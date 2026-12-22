"""Paths and tunable settings."""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field, asdict
from pathlib import Path

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".heic", ".heif", ".webp", ".gif", ".bmp", ".tif", ".tiff"}
# v0.6: videos are sorted, searched and played too (needs ffmpeg/ffprobe, bundled with the installer)
VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".3gp", ".3g2", ".avi", ".mkv", ".webm", ".mts", ".m2ts", ".wmv", ".mpg",
              ".mpeg"}
MEDIA_EXTS = IMAGE_EXTS | VIDEO_EXTS

INDEX_DIRNAME = "_index"
DB_FILENAME = "photosorter.sqlite"


def app_data_dir() -> Path:
    """Per-user app folder (%LOCALAPPDATA%\\PhotoSorter on Windows)."""
    if os.environ.get("PHOTOSORTER_HOME"):
        base = Path(os.environ["PHOTOSORTER_HOME"])
    elif sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "PhotoSorter"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "photosorter"
    base.mkdir(parents=True, exist_ok=True)
    return base


def is_frozen() -> bool:
    """True when running from the installed PhotoSorter.exe (PyInstaller build)."""
    return bool(getattr(sys, "frozen", False))


def install_dir() -> Path:
    """Folder holding PhotoSorter.exe (installed) or the source checkout (run from source)."""
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


APP_JSON = "app.json"   # v0.5: install-wide choices made in onboarding (models folder, update checks)


def load_app_config() -> dict:
    import json

    try:
        d = json.loads((app_data_dir() / APP_JSON).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def save_app_config(**changes) -> dict:
    import json

    d = load_app_config()
    d.update(changes)
    p = app_data_dir() / APP_JSON
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(d, indent=2), encoding="utf-8")
    tmp.replace(p)
    return d


def app_data_models_dir() -> Path:
    """The pre-0.9.1 default models folder (%LOCALAPPDATA%\\PhotoSorter\\models)."""
    return app_data_dir() / "models"


_active_output: Path | None = None   # output folder chosen in this process (CLI --out, GUI, setup)


def set_active_output(output_root) -> None:
    """Remember the output/library folder being used now, so the default models folder follows it."""
    global _active_output
    _active_output = Path(output_root) if output_root else None


def configured_output_root() -> Path | None:
    """The output folder in use: the one set in this process, else the one saved in gui.json."""
    if _active_output:
        return _active_output
    import json

    try:
        out = json.loads((app_data_dir() / "gui.json").read_text(encoding="utf-8")).get("output")
    except Exception:
        out = None
    return Path(out) if out else None


def library_models_dir(output_root) -> Path:
    """v0.9.1: models live inside the library, in <output>/_index/models, so they survive a Windows reinstall."""
    return Path(output_root) / INDEX_DIRNAME / "models"


def default_models_dir(output_root=None) -> Path:
    """Default models folder: <output>/_index/models when an output folder is known, else the app data folder."""
    out = Path(output_root) if output_root else configured_output_root()
    return library_models_dir(out) if out else app_data_models_dir()


def folder_has_models(folder) -> bool:
    """True when a folder holds downloaded model files (any .onnx)."""
    folder = Path(folder)
    if not folder.is_dir():
        return False
    try:
        return next(folder.rglob("*.onnx"), None) is not None
    except OSError:
        return False


def legacy_models_dirs(output_root=None) -> list[Path]:
    """Older places models may already be: <output>/models, %LOCALAPPDATA%\\PhotoSorter\\models, and (run from
    source) a models folder next to the app."""
    out = Path(output_root) if output_root else configured_output_root()
    cands = []
    if out:
        cands.append(Path(out) / "models")
    cands.append(app_data_models_dir())
    if not is_frozen():
        cands.append(install_dir() / "models")
    return cands


def adopt_models(src, dst) -> bool:
    """Copy model files from an older models folder into <output>/_index/models. Copies to a temporary folder
    first and renames it into place, so an interrupted copy never looks complete. Returns True on success."""
    import shutil

    src, dst = Path(src), Path(dst)
    tmp = dst.with_name(dst.name + ".copying")
    try:
        dst.parent.mkdir(parents=True, exist_ok=True)
        if tmp.exists():
            shutil.rmtree(tmp, ignore_errors=True)
        shutil.copytree(src, tmp, ignore=shutil.ignore_patterns("*.part"))
        if dst.exists():
            # keep anything already in the new folder (e.g. a partly downloaded file)
            for item in tmp.iterdir():
                target = dst / item.name
                if not target.exists():
                    item.replace(target)
            shutil.rmtree(tmp, ignore_errors=True)
        else:
            tmp.replace(dst)
        return folder_has_models(dst)
    except (OSError, shutil.Error):
        shutil.rmtree(tmp, ignore_errors=True)
        return False


def models_dir() -> Path:
    if os.environ.get("PHOTOSORTER_MODELS"):
        d = Path(os.environ["PHOTOSORTER_MODELS"])
    elif load_app_config().get("models_dir"):
        # v0.5: the folder picked in onboarding (models live outside the install folder, so updates keep them)
        d = Path(load_app_config()["models_dir"])
    else:
        # v0.9.1: <output>/_index/models. Backward compatible: if that folder has no models yet but an older
        # location does, copy them in once (originals stay put), so nothing is downloaded again. If the copy
        # can't be made (drive full, read-only), keep using the older folder.
        d = default_models_dir()
        out = configured_output_root()
        if out and Path(d) == library_models_dir(out) and not folder_has_models(d):
            for old in legacy_models_dirs(out):
                if old.resolve() == Path(d).resolve() or not folder_has_models(old):
                    continue
                if adopt_models(old, Path(d)):
                    break
                d = old
                break
        elif not out and not is_frozen():
            # No output folder yet, run from source: a models folder next to the app (older source installs)
            local = install_dir() / "models"
            if local.is_dir() and not folder_has_models(d):
                d = local
    d.mkdir(parents=True, exist_ok=True)
    return d


def index_dir(output_root: Path) -> Path:
    d = Path(output_root) / INDEX_DIRNAME
    d.mkdir(parents=True, exist_ok=True)
    return d


def db_path(output_root: Path) -> Path:
    return index_dir(output_root) / DB_FILENAME


@dataclass
class Settings:
    sources: list[str] = field(default_factory=list)
    output: str = ""
    use_ai: bool = True                   # image AI: type sorting, tags, near-dupe check, text search
    embedder: str = "siglip2"             # "siglip2" (default, Apache-2.0) or "clip" (MIT)
    use_faces: bool = True
    face_pack: str = "yunet_sface"        # default (MIT/Apache); "buffalo_l"/"buffalo_s" = InsightFace, non-commercial
    use_gpu: bool = True                  # DirectML on Windows, CPU fallback
    mtime_date_fallback: bool = False     # use file modified time when no EXIF/filename date
    copy_exact_duplicates: bool = False   # exact (byte-identical) copies listed in a CSV instead of copied
    phash_max_distance: int = 6
    dhash_max_distance: int = 10
    ai_dupe_min_similarity: float = 0.92
    face_min_score: float = 0.6
    face_min_size: int = 40
    face_cluster_eps: float | None = None  # cosine distance cut; None = backend default for the method
    face_cluster_min_samples: int = 2
    face_cluster_method: str = "agglomerative"   # "agglomerative" (average linkage, default, any size) or "dbscan"
    # v0.3 face quality: faces below these are kept but marked low quality and skipped when grouping
    face_quality_min_px: int = 60          # face box short side, pixels at detection scale
    face_quality_min_score: float = 0.75   # detector confidence
    face_quality_min_blur: float = 35.0    # Laplacian variance of the 112x112 grey face crop
    workers: int = max(2, min(8, (os.cpu_count() or 4)))
    ai_batch: int = 16
    # v0.4 Run in background: "background" (below-normal priority, ~half the cores, waits while you use the PC),
    # "lowest" (idle priority) or "full" (every core, normal priority)
    run_mode: str = "background"
    idle_resume_s: int = 30               # background work resumes after this many seconds without input
    # v0.6 videos
    use_videos: bool = True               # scan, copy, search and play videos (skipped if ffmpeg is missing)
    video_frames: int = 8                 # frames sampled per video for faces, AI search and duplicates (max)
    video_proxies: bool = True            # make a small H.264 copy in _index for videos a browser can't play

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Settings":
        known = {k: v for k, v in d.items() if k in cls.__dataclass_fields__}
        if "face_quality_min_px" not in d:
            # settings saved by 0.1/0.2 stored the old default "dbscan": use the 0.3 default instead
            known.pop("face_cluster_method", None)
        return cls(**known)
