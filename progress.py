"""Progress tracking module for YouTube Downloader.

Provides a ProgressTracker class that hooks into yt-dlp's progress
and postprocessor callbacks to render a live progress bar in the terminal.
"""

import sys
import time
import logging
import threading

logger = logging.getLogger(__name__)


class ProgressTracker:
    """Tracks and displays download progress for yt-dlp downloads.

    Renders a single-line progress bar using \\r overwrites, showing
    percentage, speed, ETA, and fragment info. Thread-safe for parallel
    downloads.
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._playlist_index = 0
        self._playlist_total = 0
        self._current_title = ""
        self._download_start = 0.0
        self._last_line_len = 0

    # -- Public API ----------------------------------------------------------

    def set_playlist_info(self, index: int, total: int) -> None:
        """Set the current playlist position for display prefix."""
        with self._lock:
            self._playlist_index = index
            self._playlist_total = total

    def progress_hook(self, d: dict) -> None:
        """yt-dlp progress_hooks callback.

        Called by yt-dlp during download with a dict containing status
        and progress information.
        """
        status = d.get("status")
        if status == "downloading":
            self._on_downloading(d)
        elif status == "finished":
            self._on_finished(d)
        elif status == "error":
            self._on_error(d)

    def postprocessor_hook(self, d: dict) -> None:
        """yt-dlp postprocessor_hooks callback.

        Logs post-processing steps such as merging or converting.
        """
        status = d.get("status")
        pp = d.get("postprocessor", "")
        if status == "started":
            logger.info("Post-processing: %s ...", pp)
        elif status == "finished":
            logger.info("Post-processing complete.")

    # -- Internal helpers ----------------------------------------------------

    def _on_downloading(self, d: dict) -> None:
        downloaded = d.get("downloaded_bytes", 0) or 0
        total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
        speed = d.get("speed") or 0
        eta = d.get("eta")
        frag_index = d.get("fragment_index")
        frag_count = d.get("fragment_count")
        filename = d.get("filename", "")

        if not self._download_start:
            self._download_start = time.time()
            if filename:
                self._current_title = filename.rsplit("\\", 1)[-1].rsplit("/", 1)[-1]

        # Build progress bar
        if total > 0:
            pct = min(downloaded / total * 100, 100.0)
            bar = self._build_bar(pct)
            size_str = f"{self._format_bytes(downloaded)}/{self._format_bytes(total)}"
        else:
            pct = 0.0
            bar = self._build_bar(0)
            size_str = self._format_bytes(downloaded)

        speed_str = f"{self._format_bytes(speed)}/s" if speed else "-- B/s"
        eta_str = self._format_time(eta) if eta is not None else "--:--"

        parts = [bar, f"{pct:5.1f}%", size_str, speed_str, f"ETA {eta_str}"]
        if frag_index is not None and frag_count:
            parts.append(f"frag {frag_index}/{frag_count}")

        prefix = self._get_prefix()
        line = f"\r{prefix}{' | '.join(parts)}"
        self._write_line(line)

    def _on_finished(self, d: dict) -> None:
        total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
        elapsed = d.get("elapsed") or (time.time() - self._download_start if self._download_start else 0)
        size_str = self._format_bytes(total) if total else "unknown size"
        time_str = self._format_time(elapsed)

        prefix = self._get_prefix()
        line = f"\r{prefix}Download complete: {size_str} in {time_str}"
        self._write_line(line, newline=True)

        self._download_start = 0.0
        self._current_title = ""

    def _on_error(self, d: dict) -> None:
        msg = d.get("error", "Unknown error")
        logger.error("Download error: %s", msg)
        self._download_start = 0.0

    def _get_prefix(self) -> str:
        with self._lock:
            if self._playlist_total > 0:
                return f"[{self._playlist_index}/{self._playlist_total}] "
        return ""

    def _write_line(self, line: str, newline: bool = False) -> None:
        # Pad to overwrite previous line remnants
        pad = max(self._last_line_len - len(line), 0)
        sys.stderr.write(line + " " * pad)
        if newline:
            sys.stderr.write("\n")
        sys.stderr.flush()
        self._last_line_len = len(line)

    @staticmethod
    def _build_bar(pct: float, width: int = 25) -> str:
        filled = int(width * pct / 100)
        empty = width - filled
        return f"[{'█' * filled}{'░' * empty}]"

    @staticmethod
    def _format_bytes(num_bytes) -> str:
        """Convert bytes to a human-readable string (KB, MB, GB)."""
        if num_bytes is None:
            return "0 B"
        num = float(num_bytes)
        for unit in ("B", "KB", "MB", "GB", "TB"):
            if abs(num) < 1024.0:
                return f"{num:.1f} {unit}"
            num /= 1024.0
        return f"{num:.1f} PB"

    @staticmethod
    def _format_time(seconds) -> str:
        """Convert seconds to MM:SS or HH:MM:SS string."""
        if seconds is None:
            return "--:--"
        seconds = int(seconds)
        if seconds < 0:
            return "--:--"
        hours, remainder = divmod(seconds, 3600)
        minutes, secs = divmod(remainder, 60)
        if hours > 0:
            return f"{hours}:{minutes:02d}:{secs:02d}"
        return f"{minutes:02d}:{secs:02d}"
