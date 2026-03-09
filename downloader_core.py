"""Core download engine for YouTube Downloader.

Contains the VideoDownloader class (yt-dlp interaction, detection, sanitization,
simulate mode, temp cleanup) and the DownloadQueue class (multi-URL queue with
optional parallel execution and detailed reporting).
"""

import os
import re
import glob
import time
import shutil
import logging
import concurrent.futures
from typing import Optional

import yt_dlp

from progress import ProgressTracker

logger = logging.getLogger(__name__)


def _has_ffmpeg() -> bool:
    """Return True if ffmpeg is available on PATH."""
    return shutil.which("ffmpeg") is not None

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

QUALITY_MAP = {
    "best": "bestvideo+bestaudio/best",
    "1080": "bestvideo[height<=1080]+bestaudio/best[height<=1080]",
    "720": "bestvideo[height<=720]+bestaudio/best[height<=720]",
    "audio": "bestaudio/best",
}

# Fallback when ffmpeg is not installed (use pre-merged single-stream formats)
QUALITY_MAP_NO_FFMPEG = {
    "best": "best",
    "1080": "best[height<=1080]",
    "720": "best[height<=720]",
    "audio": "bestaudio/best",
}

_WINDOWS_RESERVED = re.compile(
    r"^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(\.|$)", re.IGNORECASE
)
_UNSAFE_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_COLLAPSE_UNDERSCORES = re.compile(r"_{2,}")
_COLLAPSE_SPACES = re.compile(r" {2,}")

_CHANNEL_URL_PATTERNS = re.compile(
    r"youtube\.com/(?:channel/|c/|user/|@)", re.IGNORECASE
)

_MAX_FILENAME_LEN = 200


# ---------------------------------------------------------------------------
# VideoDownloader
# ---------------------------------------------------------------------------


class VideoDownloader:
    """Wraps yt-dlp to download YouTube videos, playlists, and channels.

    Features: quality selection, subtitle download, cookie support, concurrent
    fragment downloads, download resume, download archive, rate limiting,
    max-filesize filter, simulate mode, custom filename templates, automatic
    directory creation, and temporary-file cleanup.
    """

    def __init__(
        self,
        output_dir: str = "./downloads",
        quality: str = "best",
        subtitles: bool = False,
        cookies: Optional[str] = None,
        concurrent_fragments: int = 4,
        archive_file: Optional[str] = None,
        filename_template: Optional[str] = None,
        rate_limit: Optional[int] = None,
        max_filesize: Optional[int] = None,
        simulate: bool = False,
        log_file: Optional[str] = None,
    ):
        self.output_dir = os.path.abspath(output_dir)
        self.quality = quality
        self.subtitles = subtitles
        self.cookies = cookies
        self.concurrent_fragments = concurrent_fragments
        self.archive_file = archive_file
        self.filename_template = filename_template
        self.rate_limit = rate_limit
        self.max_filesize = max_filesize
        self.simulate = simulate

        self.progress = ProgressTracker()
        self._setup_logging(log_file)

    # -- Logging setup -------------------------------------------------------

    @staticmethod
    def _setup_logging(log_file: Optional[str]) -> None:
        root = logging.getLogger()
        if log_file:
            fh = logging.FileHandler(log_file, encoding="utf-8")
            fh.setLevel(root.level)
            fh.setFormatter(
                logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
            )
            root.addHandler(fh)
            logger.debug("Logging to file: %s", log_file)

    # -- Public API ----------------------------------------------------------

    def download(self, url: str) -> dict:
        """Download a video, playlist, or channel.

        Returns a result dict: {url, status, title, error, elapsed, size}.
        """
        result = {
            "url": url,
            "status": "success",
            "title": "",
            "error": None,
            "elapsed": 0.0,
            "size": 0,
        }
        start = time.time()

        try:
            media_type, info = self.detect_type(url)
            title = info.get("title") or info.get("playlist_title") or url
            result["title"] = title

            if self.simulate:
                self._simulate(url, info, media_type)
                result["status"] = "simulated"
                return result

            if media_type == "video":
                logger.info("Video: %s", title)
                # Fetch full info (with formats) for the formats table
                full_info = self._fetch_full_info(url)
                format_override = None
                if full_info:
                    self._show_formats(full_info)
                    self._estimate_filesize(full_info)
                    format_override = self._prompt_format_choice(
                        full_info.get("formats") or []
                    )
                else:
                    self._estimate_filesize(info)
                self._ensure_output_dir()
                self._download_single(url, format_override=format_override)

            elif media_type in ("playlist", "channel"):
                count = info.get("playlist_count") or "unknown"
                label = "Channel" if media_type == "channel" else "Playlist"
                logger.info("%s: %s (%s videos)", label, title, count)
                self._ensure_output_dir(
                    is_playlist=True,
                    playlist_title=title,
                )
                self._download_playlist(url)

        except yt_dlp.utils.DownloadError as exc:
            result["status"] = "failed"
            result["error"] = str(exc)
            logger.error("Download failed: %s", exc)
        except FileNotFoundError:
            result["status"] = "failed"
            result["error"] = "ffmpeg not found"
            logger.error(
                "ffmpeg was not found. It is required for merging formats "
                "and audio extraction. Install it and ensure it is on PATH."
            )
        except PermissionError as exc:
            result["status"] = "failed"
            result["error"] = f"Permission denied: {exc}"
            logger.error("Permission denied: %s", exc)
        except Exception as exc:
            result["status"] = "failed"
            result["error"] = str(exc)
            logger.error("Unexpected error: %s", exc)
            logger.debug("Traceback:", exc_info=True)
        finally:
            result["elapsed"] = time.time() - start
            if not self.simulate:
                self.cleanup_temp_files()

        return result

    # -- Detection -----------------------------------------------------------

    def detect_type(self, url: str) -> tuple:
        """Detect whether *url* points to a video, playlist, or channel.

        Returns (media_type, info_dict).  media_type is one of
        ``"video"``, ``"playlist"``, or ``"channel"``.
        """
        ydl_opts = {
            "quiet": True,
            "no_warnings": True,
            "extract_flat": "in_playlist",
            "noplaylist": False,
        }
        self._apply_cookie_opts(ydl_opts)

        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)

        if info is None:
            raise yt_dlp.utils.DownloadError(
                f"Could not retrieve info for: {url}"
            )

        is_playlist = (
            info.get("_type") == "playlist" or "entries" in info
        )

        if is_playlist and _CHANNEL_URL_PATTERNS.search(url):
            return "channel", info
        if is_playlist:
            return "playlist", info
        return "video", info

    # -- Full info fetch (for formats table) --------------------------------

    def _fetch_full_info(self, url: str) -> Optional[dict]:
        """Fetch full video info including all available formats."""
        try:
            ydl_opts = {
                "quiet": True,
                "no_warnings": True,
                "noplaylist": True,
            }
            self._apply_cookie_opts(ydl_opts)
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                return ydl.extract_info(url, download=False)
        except Exception:
            logger.debug("Could not fetch full format info", exc_info=True)
            return None

    # -- Show available formats ----------------------------------------------

    @staticmethod
    def _show_formats(info: dict) -> None:
        """Display a table of available download formats before downloading."""
        formats = info.get("formats") or []
        if not formats:
            return

        fmt_bytes = ProgressTracker._format_bytes

        logger.info("")
        logger.info("Available formats:")
        logger.info(
            "  %-6s  %-5s  %-10s  %-10s  %-12s  %s",
            "ID", "EXT", "RESOLUTION", "FILESIZE", "VCODEC", "ACODEC",
        )
        logger.info("  %s", "-" * 65)

        # Group: video+audio (pre-merged), video-only, audio-only
        shown = set()
        for f in formats:
            fid = f.get("format_id", "?")
            if fid in shown:
                continue
            shown.add(fid)

            ext = f.get("ext", "?")
            height = f.get("height")
            width = f.get("width")
            res = f"{width}x{height}" if width and height else (
                f"{height}p" if height else "audio"
            )
            size = fmt_bytes(f.get("filesize") or f.get("filesize_approx")) if (
                f.get("filesize") or f.get("filesize_approx")
            ) else "~"
            vcodec = f.get("vcodec", "none")
            if vcodec == "none":
                vcodec = "-"
            else:
                vcodec = vcodec.split(".")[0]  # shorten e.g. avc1.4d401f → avc1
            acodec = f.get("acodec", "none")
            if acodec == "none":
                acodec = "-"
            else:
                acodec = acodec.split(".")[0]

            logger.info(
                "  %-6s  %-5s  %-10s  %-10s  %-12s  %s",
                fid, ext, res, size, vcodec, acodec,
            )

        logger.info("")

    # -- Interactive format selection ----------------------------------------

    def _prompt_format_choice(self, formats: list) -> Optional[str]:
        """Ask the user to pick a format before downloading.

        Accepts a format ID (e.g. ``137``), a resolution shortcut
        (e.g. ``720``, ``1080``, ``best``, ``audio``), or Enter to
        use the default (from ``-q``).

        Returns a yt-dlp format string, or ``None`` to use the default.
        """
        ffmpeg_available = _has_ffmpeg()
        default_label = self.quality

        # Collect valid format IDs for validation
        valid_ids = {f.get("format_id") for f in formats if f.get("format_id")}

        # Collect available resolutions
        resolutions = sorted(
            {f["height"] for f in formats if f.get("height")}, reverse=True
        )
        res_hint = ", ".join(str(r) for r in resolutions[:6])

        print()
        print(
            f"  Enter format ID (e.g. 137), resolution ({res_hint}),"
        )
        print(
            f"  'best', 'audio', or press Enter for default [{default_label}]: ",
            end="",
        )

        try:
            choice = input().strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return None

        if not choice:
            logger.info("Using default quality: %s", default_label)
            return None

        # Exact format ID
        if choice in valid_ids:
            logger.info("Selected format ID: %s", choice)
            return choice

        # Resolution shortcut (e.g. "720", "1080")
        if choice.rstrip("p").isdigit():
            height = int(choice.rstrip("p"))
            if ffmpeg_available:
                fmt = (
                    f"bestvideo[height<={height}]+bestaudio"
                    f"/best[height<={height}]"
                )
            else:
                fmt = f"best[height<={height}]"
            logger.info("Selected resolution: %sp", height)
            return fmt

        # Keywords
        if choice.lower() == "best":
            logger.info("Selected: best quality")
            return None  # let build_ydl_opts handle it with quality="best"

        if choice.lower() == "audio":
            logger.info("Selected: audio only")
            self.quality = "audio"  # switch mode so build_ydl_opts adds postprocessor
            return None

        logger.warning("Unrecognised choice '%s' — using default: %s", choice, default_label)
        return None

    # -- Filename sanitization -----------------------------------------------

    @staticmethod
    def sanitize_filename(name: str) -> str:
        """Make *name* safe for use as a filename on any OS.

        Handles forbidden characters, control characters, Windows reserved
        names, leading/trailing dots and spaces, and excessive length.
        """
        if not name:
            return "download"

        # Replace unsafe characters
        name = _UNSAFE_CHARS.sub("_", name)

        # Collapse duplicate underscores and spaces
        name = _COLLAPSE_UNDERSCORES.sub("_", name)
        name = _COLLAPSE_SPACES.sub(" ", name)

        # Strip leading/trailing problematic characters
        name = name.strip(" .\t\n\r-")

        # Handle Windows reserved names
        if _WINDOWS_RESERVED.match(name):
            name = f"_{name}"

        # Truncate
        if len(name) > _MAX_FILENAME_LEN:
            name = name[:_MAX_FILENAME_LEN].rstrip(" .")

        return name or "download"

    # -- Filesize estimation -------------------------------------------------

    @staticmethod
    def _estimate_filesize(info: dict) -> None:
        size = info.get("filesize") or info.get("filesize_approx")
        if size:
            logger.info(
                "Estimated size: ~%s", ProgressTracker._format_bytes(size)
            )
        else:
            logger.info("Estimated size: unknown")

    # -- Directory management ------------------------------------------------

    def _ensure_output_dir(
        self,
        is_playlist: bool = False,
        playlist_title: Optional[str] = None,
    ) -> None:
        os.makedirs(self.output_dir, exist_ok=True)
        if is_playlist and playlist_title and not self.filename_template:
            safe_title = self.sanitize_filename(playlist_title)
            subdir = os.path.join(self.output_dir, safe_title)
            os.makedirs(subdir, exist_ok=True)
            logger.debug("Output directory: %s", subdir)
        else:
            logger.debug("Output directory: %s", self.output_dir)

    # -- yt-dlp options builder ----------------------------------------------

    def build_ydl_opts(self, is_playlist: bool = False) -> dict:
        """Build the full yt-dlp options dict from stored configuration."""
        ffmpeg_available = _has_ffmpeg()
        if not ffmpeg_available and self.quality == "audio":
            logger.error(
                "ffmpeg is required for audio extraction (MP3). "
                "Install it and ensure it is on PATH."
            )
            raise FileNotFoundError("ffmpeg not found")
        if not ffmpeg_available:
            logger.debug(
                "ffmpeg not found — using pre-merged formats."
            )
            qmap = QUALITY_MAP_NO_FFMPEG
        else:
            qmap = QUALITY_MAP

        quality = self.quality
        # For playlists, default to 1080p (falls back to best available)
        if is_playlist and quality == "best":
            quality = "1080"
        fmt = qmap.get(quality, qmap["best"])

        # Output template
        if self.filename_template:
            outtmpl = os.path.join(self.output_dir, self.filename_template)
        elif is_playlist:
            outtmpl = os.path.join(
                self.output_dir,
                "%(playlist_title)s",
                "%(playlist_index)03d - %(title)s.%(ext)s",
            )
        else:
            outtmpl = os.path.join(self.output_dir, "%(title)s.%(ext)s")

        opts = {
            "format": fmt,
            "outtmpl": outtmpl,
            "outtmpl_na_placeholder": "_",
            "restrictfilenames": False,
            "windowsfilenames": True,
            # Resume
            "continuedl": True,
            # Concurrent fragments
            "concurrent_fragment_downloads": self.concurrent_fragments,
            # Retry / resilience
            "retries": 3,
            "fragment_retries": 5,
            "file_access_retries": 3,
            "ignoreerrors": is_playlist,
            # Rate-limit protection for large playlists
            "sleep_interval_requests": 1,
            # Lazy playlist iteration (memory-safe for huge playlists)
            "lazy_playlist": True,
            # Merge output (mp4 preferred, only when ffmpeg is available)
            **({
                "merge_output_format": "mp4",
            } if ffmpeg_available else {}),
            # Progress hooks
            "progress_hooks": [self.progress.progress_hook],
            "postprocessor_hooks": [self.progress.postprocessor_hook],
            # Logging
            "quiet": False,
            "no_warnings": True,
            "noprogress": True,  # we render our own progress
        }

        # Audio-only postprocessor
        if self.quality == "audio":
            opts["postprocessors"] = [
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": "192",
                }
            ]
            opts.pop("merge_output_format", None)

        # Subtitles
        if self.subtitles:
            opts["writesubtitles"] = True
            opts["writeautomaticsub"] = True
            opts["subtitleslangs"] = ["en", "en-auto"]

        # Cookies
        self._apply_cookie_opts(opts)

        # Rate limit
        if self.rate_limit:
            opts["ratelimit"] = self.rate_limit

        # Max filesize
        if self.max_filesize:
            opts["match_filter"] = yt_dlp.utils.match_filter_func(
                f"filesize < {self.max_filesize}"
            )

        # Download archive
        if self.archive_file:
            opts["download_archive"] = self.archive_file

        # Simulate / dry-run
        if self.simulate:
            opts["simulate"] = True
            opts["skip_download"] = True

        return opts

    # -- Download methods ----------------------------------------------------

    def _download_single(self, url: str, format_override: Optional[str] = None) -> None:
        opts = self.build_ydl_opts(is_playlist=False)
        if format_override:
            opts["format"] = format_override
        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.download([url])

    def _download_playlist(self, url: str) -> None:
        opts = self.build_ydl_opts(is_playlist=True)
        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.download([url])

    # -- Simulate mode -------------------------------------------------------

    def _simulate(self, url: str, info: dict, media_type: str) -> None:
        """Print metadata without downloading anything."""
        logger.info("=== SIMULATE MODE (dry run) ===")

        if media_type == "video":
            self._simulate_video(info)
        else:
            self._simulate_playlist(info, media_type)

    def _simulate_video(self, info: dict) -> None:
        title = info.get("title", "Unknown")
        duration = info.get("duration")
        size = info.get("filesize") or info.get("filesize_approx")
        uploader = info.get("uploader", "Unknown")

        logger.info("Title    : %s", title)
        logger.info("Uploader : %s", uploader)
        logger.info(
            "Duration : %s",
            ProgressTracker._format_time(duration),
        )
        logger.info(
            "Size     : %s",
            ProgressTracker._format_bytes(size) if size else "unknown",
        )

        # List available formats (top 5 by resolution)
        formats = info.get("formats") or []
        if formats:
            seen = set()
            logger.info("Available qualities:")
            for f in reversed(formats):
                h = f.get("height")
                if h and h not in seen:
                    seen.add(h)
                    logger.info(
                        "  %sp  %s  %s",
                        h,
                        f.get("ext", "?"),
                        ProgressTracker._format_bytes(f.get("filesize"))
                        if f.get("filesize")
                        else "",
                    )
                if len(seen) >= 5:
                    break

        # Subtitles
        subs = info.get("subtitles") or {}
        auto_subs = info.get("automatic_captions") or {}
        if subs or auto_subs:
            langs = sorted(set(list(subs.keys()) + list(auto_subs.keys())))
            logger.info("Subtitles: %s", ", ".join(langs[:15]))
        else:
            logger.info("Subtitles: none available")

    def _simulate_playlist(self, info: dict, media_type: str) -> None:
        label = "Channel" if media_type == "channel" else "Playlist"
        title = info.get("title") or info.get("playlist_title") or "Unknown"
        count = info.get("playlist_count")

        logger.info("%s: %s", label, title)
        logger.info("Total videos: %s", count if count else "unknown")

        entries = info.get("entries") or []
        total_duration = 0
        listed = 0
        for i, entry in enumerate(entries, 1):
            if entry is None:
                continue
            etitle = entry.get("title", "Untitled")
            edur = entry.get("duration")
            dur_str = ProgressTracker._format_time(edur) if edur else "--:--"
            if edur:
                total_duration += edur
            logger.info("  %3d. %s  [%s]", i, etitle, dur_str)
            listed += 1

        logger.info("Listed: %d videos", listed)
        if total_duration:
            logger.info(
                "Total duration: %s",
                ProgressTracker._format_time(total_duration),
            )

    # -- Cookie helper -------------------------------------------------------

    def _apply_cookie_opts(self, opts: dict) -> None:
        """Add cookie-related keys to *opts* based on self.cookies."""
        if not self.cookies:
            return
        browsers = {"chrome", "firefox", "edge", "opera", "brave", "chromium", "safari", "vivaldi"}
        if self.cookies.lower() in browsers:
            opts["cookiesfrombrowser"] = (self.cookies.lower(),)
        else:
            opts["cookiefile"] = self.cookies

    # -- Temp file cleanup ---------------------------------------------------

    def cleanup_temp_files(self, directory: Optional[str] = None) -> None:
        """Remove leftover .part / .ytdl / .temp / .tmp files."""
        target = directory or self.output_dir
        if not os.path.isdir(target):
            return

        patterns = ("*.part", "*.ytdl", "*.temp", "*.tmp")
        removed = 0
        for pattern in patterns:
            for filepath in glob.glob(
                os.path.join(target, "**", pattern), recursive=True
            ):
                try:
                    os.remove(filepath)
                    logger.debug("Removed temp file: %s", filepath)
                    removed += 1
                except OSError:
                    pass

        if removed:
            logger.info("Cleaned up %d temporary file(s)", removed)


# ---------------------------------------------------------------------------
# DownloadQueue
# ---------------------------------------------------------------------------


class DownloadQueue:
    """Queue multiple URLs for download with optional parallelism.

    Collects per-item results and prints a detailed report on completion.
    """

    def __init__(
        self,
        downloader: VideoDownloader,
        parallel: int = 1,
    ):
        self.downloader = downloader
        self.parallel = max(parallel, 1)
        self._queue: list[str] = []
        self._results: list[dict] = []

    def add(self, url: str) -> None:
        self._queue.append(url)
        logger.info("Queued: %s (position %d)", url, len(self._queue))

    def process(self) -> None:
        """Download all queued URLs and print a summary report."""
        if not self._queue:
            logger.warning("Download queue is empty.")
            return

        logger.info(
            "Starting queue: %d URL(s), parallel=%d",
            len(self._queue),
            self.parallel,
        )
        queue_start = time.time()

        if self.parallel <= 1:
            self._process_sequential()
        else:
            self._process_parallel()

        queue_elapsed = time.time() - queue_start
        self._print_report(queue_elapsed)

    # -- Sequential / parallel execution -------------------------------------

    def _process_sequential(self) -> None:
        for url in self._queue:
            result = self.downloader.download(url)
            self._results.append(result)

    def _process_parallel(self) -> None:
        with concurrent.futures.ThreadPoolExecutor(
            max_workers=self.parallel
        ) as executor:
            future_map = {
                executor.submit(self._download_one, url): url
                for url in self._queue
            }
            for future in concurrent.futures.as_completed(future_map):
                result = future.result()
                self._results.append(result)

    def _download_one(self, url: str) -> dict:
        """Thread-safe wrapper — each call creates its own YoutubeDL."""
        return self.downloader.download(url)

    # -- Report --------------------------------------------------------------

    def _print_report(self, total_elapsed: float) -> None:
        sep = "\u2550" * 55
        thin = "\u2500" * 55

        success = [r for r in self._results if r["status"] == "success"]
        failed = [r for r in self._results if r["status"] == "failed"]
        skipped = [r for r in self._results if r["status"] == "skipped"]
        simulated = [r for r in self._results if r["status"] == "simulated"]

        total_size = sum(r.get("size", 0) for r in success)

        lines = [
            "",
            sep,
            "  Download Report",
            sep,
        ]

        for r in self._results:
            title = r.get("title", r["url"])[:40]
            elapsed_str = ProgressTracker._format_time(r.get("elapsed", 0))

            if r["status"] == "success":
                size_str = ProgressTracker._format_bytes(r.get("size", 0))
                lines.append(f"  \u2713 {title:<42} {size_str:>10}  {elapsed_str}")
            elif r["status"] == "failed":
                err = (r.get("error") or "Unknown error")[:35]
                lines.append(f"  \u2717 {title:<42} ERROR: {err}")
            elif r["status"] == "skipped":
                lines.append(f"  \u2298 {title:<42} SKIPPED: Already in archive")
            elif r["status"] == "simulated":
                lines.append(f"  ~ {title:<42} SIMULATED")

        lines.append(thin)
        lines.append(
            f"  Total: {len(self._results)} | "
            f"Success: {len(success)} | "
            f"Failed: {len(failed)} | "
            f"Skipped: {len(skipped)}"
            + (f" | Simulated: {len(simulated)}" if simulated else "")
        )
        if total_size:
            lines.append(
                f"  Total size: {ProgressTracker._format_bytes(total_size)} | "
                f"Total time: {ProgressTracker._format_time(total_elapsed)}"
            )
        else:
            lines.append(
                f"  Total time: {ProgressTracker._format_time(total_elapsed)}"
            )
        lines.append(sep)

        report = "\n".join(lines)
        print(report)
        logger.info(report)
