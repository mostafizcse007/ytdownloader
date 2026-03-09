#!/usr/bin/env python3
"""YouTube Downloader — CLI entry point.

Downloads YouTube videos, playlists, and channels using yt-dlp with
support for quality selection, subtitles, cookies, download archive,
rate limiting, parallel downloads, simulate mode, and more.

Usage:
    python downloader.py <URL> [options]
    python downloader.py <URL1> <URL2> ... [options]
"""

import os
import re
import sys
import logging
import argparse

from downloader_core import VideoDownloader, DownloadQueue

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_SIZE_RE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*([KMGT]?)B?\s*$", re.IGNORECASE)

_SIZE_MULTIPLIERS = {
    "": 1,
    "K": 1024,
    "M": 1024 ** 2,
    "G": 1024 ** 3,
    "T": 1024 ** 4,
}


def parse_size(size_str: str) -> int:
    """Parse a human-readable size string into bytes.

    Examples: ``"5M"`` → 5242880, ``"500K"`` → 512000, ``"2G"`` → 2147483648.
    """
    match = _SIZE_RE.match(size_str)
    if not match:
        raise argparse.ArgumentTypeError(
            f"Invalid size format: '{size_str}'. "
            "Use a number followed by K, M, G, or T (e.g. 5M, 500K, 2G)."
        )
    value = float(match.group(1))
    unit = match.group(2).upper()
    return int(value * _SIZE_MULTIPLIERS[unit])


# ---------------------------------------------------------------------------
# Argument parser
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="downloader.py",
        description=(
            "Download YouTube videos, playlists, and channels. "
            "Powered by yt-dlp."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples:\n"
            "  python downloader.py https://youtube.com/watch?v=ID\n"
            "  python downloader.py https://youtube.com/playlist?list=ID -q 720\n"
            "  python downloader.py https://youtube.com/@channel -q audio\n"
            "  python downloader.py URL1 URL2 URL3 -p 3\n"
            "  python downloader.py URL --simulate\n"
        ),
    )

    parser.add_argument(
        "urls",
        nargs="+",
        metavar="URL",
        help="One or more YouTube URLs (video, playlist, or channel).",
    )
    parser.add_argument(
        "-q",
        "--quality",
        choices=["best", "1080", "720", "audio"],
        default="best",
        help="Video quality / format (default: best).",
    )
    parser.add_argument(
        "-o",
        "--output",
        default="./downloads",
        help="Download directory (default: ./downloads). Created automatically.",
    )
    parser.add_argument(
        "-s",
        "--subtitles",
        action="store_true",
        help="Download English subtitles (including auto-generated).",
    )
    parser.add_argument(
        "-c",
        "--cookies",
        default=None,
        help=(
            "Cookie source: path to a cookies.txt file, or a browser name "
            "(chrome, firefox, edge, brave, opera, chromium, safari, vivaldi)."
        ),
    )
    parser.add_argument(
        "-f",
        "--fragments",
        type=int,
        default=4,
        help="Concurrent fragment downloads per video (default: 4).",
    )
    parser.add_argument(
        "-a",
        "--archive",
        default=None,
        metavar="FILE",
        help=(
            "Download archive file. Videos already recorded here are skipped "
            "on re-run (e.g. archive.txt)."
        ),
    )
    parser.add_argument(
        "-t",
        "--template",
        default=None,
        metavar="TMPL",
        help=(
            "Custom filename template using yt-dlp syntax "
            '(e.g. "%%(uploader)s - %%(title)s.%%(ext)s").'
        ),
    )
    parser.add_argument(
        "-r",
        "--rate-limit",
        default=None,
        metavar="RATE",
        help="Download speed limit (e.g. 5M, 500K, 2G).",
    )
    parser.add_argument(
        "--max-filesize",
        default=None,
        metavar="SIZE",
        help="Skip videos larger than SIZE (e.g. 500M, 2G).",
    )
    parser.add_argument(
        "-p",
        "--parallel",
        type=int,
        default=1,
        help="Parallel video downloads when using multiple URLs (default: 1).",
    )
    parser.add_argument(
        "--simulate",
        action="store_true",
        help="Dry run — show video/playlist info without downloading.",
    )
    parser.add_argument(
        "--log-file",
        default=None,
        metavar="FILE",
        help="Write timestamped log entries to FILE (append mode).",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Enable debug-level logging.",
    )

    return parser


# ---------------------------------------------------------------------------
# Logging configuration
# ---------------------------------------------------------------------------


def setup_logging(verbose: bool = False) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter("[%(levelname)s] %(message)s"))
    root = logging.getLogger()
    root.setLevel(level)
    root.addHandler(handler)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    setup_logging(args.verbose)

    # Parse size arguments
    rate_limit = None
    if args.rate_limit:
        try:
            rate_limit = parse_size(args.rate_limit)
        except argparse.ArgumentTypeError as exc:
            logger.error(str(exc))
            return 1

    max_filesize = None
    if args.max_filesize:
        try:
            max_filesize = parse_size(args.max_filesize)
        except argparse.ArgumentTypeError as exc:
            logger.error(str(exc))
            return 1

    # Build downloader
    downloader = VideoDownloader(
        output_dir=args.output,
        quality=args.quality,
        subtitles=args.subtitles,
        cookies=args.cookies,
        concurrent_fragments=args.fragments,
        archive_file=args.archive,
        filename_template=args.template,
        rate_limit=rate_limit,
        max_filesize=max_filesize,
        simulate=args.simulate,
        log_file=args.log_file,
    )

    try:
        if len(args.urls) == 1:
            result = downloader.download(args.urls[0])
            if result["status"] == "failed":
                return 1
        else:
            queue = DownloadQueue(downloader, parallel=args.parallel)
            for url in args.urls:
                queue.add(url)
            queue.process()
    except KeyboardInterrupt:
        logger.info("\nDownload interrupted by user.")
        return 130
    except Exception as exc:
        logger.error("Fatal error: %s", exc)
        logger.debug("Traceback:", exc_info=True)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
