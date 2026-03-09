# YouTube Downloader

A powerful command-line tool to download YouTube videos, playlists, and entire channels. Built on top of [yt-dlp](https://github.com/yt-dlp/yt-dlp) with a user-friendly interface, live progress bars, interactive format selection, and batch downloading support.

---

## Table of Contents

- [Features](#features)
- [Requirements](#requirements)
- [Installation](#installation)
- [Quick Start](#quick-start)
- [Step-by-Step Guide](#step-by-step-guide)
  - [Downloading a Single Video](#1-downloading-a-single-video)
  - [Choosing Video Quality](#2-choosing-video-quality)
  - [Interactive Format Selection](#3-interactive-format-selection)
  - [Changing the Download Directory](#4-changing-the-download-directory)
  - [Downloading a Playlist](#5-downloading-a-playlist)
  - [Downloading a Channel](#6-downloading-a-channel)
  - [Downloading Multiple URLs at Once](#7-downloading-multiple-urls-at-once)
  - [Parallel Downloads](#8-parallel-downloads)
  - [Downloading Subtitles](#9-downloading-subtitles)
  - [Using Cookies for Restricted Videos](#10-using-cookies-for-restricted-videos)
  - [Rate Limiting](#11-rate-limiting)
  - [Skipping Large Files](#12-skipping-large-files)
  - [Download Archive — Skip Already Downloaded](#13-download-archive--skip-already-downloaded)
  - [Custom Filename Template](#14-custom-filename-template)
  - [Simulate / Dry Run Mode](#15-simulate--dry-run-mode)
  - [Concurrent Fragment Downloads](#16-concurrent-fragment-downloads)
  - [Logging to a File](#17-logging-to-a-file)
  - [Verbose / Debug Mode](#18-verbose--debug-mode)
- [CLI Reference](#cli-reference)
- [Download Report](#download-report)
- [Progress Bar](#progress-bar)
- [Project Structure](#project-structure)
- [Troubleshooting](#troubleshooting)
- [License](#license)

---

## Features

| Feature | Description |
|---|---|
| **Video / Playlist / Channel** | Auto-detects the URL type and handles each appropriately |
| **Quality selection** | `best`, `1080p`, `720p`, or `audio` (MP3 192 kbps) |
| **Interactive format picker** | View all available formats and choose one before downloading |
| **Live progress bar** | Real-time display of percentage, speed, ETA, and fragment info |
| **Subtitle download** | English subtitles including auto-generated captions |
| **Download resume** | Interrupted downloads resume automatically from `.part` files |
| **Concurrent fragments** | Speeds up DASH/HLS with parallel fragment fetching |
| **Cookie support** | Cookies from your browser or a `cookies.txt` file for restricted content |
| **Download archive** | Skip already-downloaded videos on re-runs |
| **Custom filename template** | Use any yt-dlp output template for filenames |
| **Rate limiting** | Cap download speed to avoid bandwidth hogging |
| **Max filesize filter** | Skip videos exceeding a size limit |
| **Simulate / dry-run** | Preview metadata without downloading anything |
| **Download queue** | Queue multiple URLs with optional parallel execution |
| **Parallel downloads** | Download multiple videos simultaneously |
| **Detailed download report** | Summary of successes, failures, and skipped items after batch downloads |
| **File logging** | Persistent timestamped log file for troubleshooting |
| **Temp file cleanup** | Automatic removal of `.part`/`.ytdl`/`.temp`/`.tmp` leftovers |
| **Filename sanitization** | Handles special chars, Windows reserved names, and long paths |

---

## Requirements

- **Python 3.8** or newer
- **yt-dlp** (installed automatically via `requirements.txt`)
- **ffmpeg** (optional but **strongly recommended**) — required for:
  - Merging separate video + audio streams (best quality downloads)
  - Audio-only downloads (MP3 extraction)
  - Subtitle embedding

> **Without ffmpeg**, the downloader still works but falls back to pre-merged single-stream formats, which may be lower quality. Audio-only mode (`-q audio`) will **not** work without ffmpeg.

---

## Installation

Follow these steps to set up the project on your machine.

### Step 1: Clone the repository

```bash
git clone https://github.com/YOUR_USERNAME/youtube_downloader.git
cd youtube_downloader
```

### Step 2: Create a virtual environment (recommended)

```bash
python -m venv venv
```

Activate it:

- **Windows:**
  ```bash
  venv\Scripts\activate
  ```
- **macOS / Linux:**
  ```bash
  source venv/bin/activate
  ```

### Step 3: Install Python dependencies

```bash
pip install -r requirements.txt
```

### Step 4: Install ffmpeg (optional but recommended)

| OS | Command |
|---|---|
| **Windows** | Download from [ffmpeg.org](https://ffmpeg.org/download.html) and add to your system `PATH`, or run `choco install ffmpeg` if you use [Chocolatey](https://chocolatey.org/) |
| **macOS** | `brew install ffmpeg` |
| **Linux (Debian/Ubuntu)** | `sudo apt install ffmpeg` |

To verify ffmpeg is installed, run:
```bash
ffmpeg -version
```

---

## Quick Start

Download a video with default settings (best quality, saved to `./downloads`):

```bash
python downloader.py https://www.youtube.com/watch?v=VIDEO_ID
```

That's it! The video will appear in the `downloads/` folder.

---

## Step-by-Step Guide

### 1. Downloading a Single Video

```bash
python downloader.py https://www.youtube.com/watch?v=dQw4w9WgXcQ
```

What happens:
1. The tool detects that the URL is a single video.
2. It fetches the video info and displays a **table of all available formats**.
3. It shows the **estimated filesize**.
4. It **prompts you to pick a format** (or press Enter for the default).
5. The video downloads with a **live progress bar** showing percentage, speed, and ETA.
6. After download, any **temporary files** are automatically cleaned up.

---

### 2. Choosing Video Quality

Use the `-q` / `--quality` flag:

| Quality | Command | Description |
|---|---|---|
| Best | `python downloader.py URL` | Default — downloads best available quality |
| 1080p | `python downloader.py URL -q 1080` | Full HD |
| 720p | `python downloader.py URL -q 720` | HD |
| Audio only | `python downloader.py URL -q audio` | Extracts MP3 at 192 kbps (requires ffmpeg) |

**Examples:**
```bash
# 720p
python downloader.py https://www.youtube.com/watch?v=VIDEO_ID -q 720

# 1080p
python downloader.py https://www.youtube.com/watch?v=VIDEO_ID -q 1080

# Audio only (MP3)
python downloader.py https://www.youtube.com/watch?v=VIDEO_ID -q audio
```

---

### 3. Interactive Format Selection

Before every video download, a table of all available formats is displayed:

```
Available formats:
  ID      EXT    RESOLUTION  FILESIZE    VCODEC        ACODEC
  -----------------------------------------------------------------
  249     webm   audio       1.5 MB      -             opus
  251     webm   audio       3.0 MB      -             opus
  394     mp4    256x144     2.1 MB      av01          -
  18      mp4    640x360     8.5 MB      avc1          mp4a
  137     mp4    1920x1080   50.2 MB     avc1          -
```

You will be prompted to choose:

```
  Enter format ID (e.g. 137), resolution (1080, 720, 480, 360, 144),
  'best', 'audio', or press Enter for default [best]:
```

You can type:
- A **format ID** (e.g. `137`) → downloads that exact format
- A **resolution** (e.g. `720` or `1080p`) → downloads at that quality
- `best` → best available quality
- `audio` → audio only
- Press **Enter** → uses the default quality from the `-q` flag

---

### 4. Changing the Download Directory

By default, videos are saved to `./downloads`. Use `-o` / `--output` to change it:

```bash
python downloader.py URL -o "D:\My Videos"
python downloader.py URL -o ~/Videos/YouTube
python downloader.py URL -o /home/user/videos
```

The directory is **created automatically** if it doesn't exist.

---

### 5. Downloading a Playlist

Just pass a playlist URL — the tool detects it automatically:

```bash
python downloader.py https://www.youtube.com/playlist?list=PLAYLIST_ID
```

What happens:
- Videos are saved in a **subfolder named after the playlist** (e.g. `downloads/My Playlist/`).
- Filenames are **prefixed with the playlist index** (e.g. `001 - Video Title.mp4`).
- Playlists default to **1080p quality** (falls back to best available).
- **Errors on individual videos are skipped** — the rest of the playlist continues.
- Playlists are processed **lazily** (memory-safe for huge playlists).

Download a playlist in 720p:
```bash
python downloader.py https://www.youtube.com/playlist?list=PLAYLIST_ID -q 720
```

---

### 6. Downloading a Channel

```bash
python downloader.py https://www.youtube.com/@ChannelName
```

Works exactly like playlists — all public videos from the channel are downloaded into a named subfolder. Also supports these URL formats:
- `https://www.youtube.com/channel/CHANNEL_ID`
- `https://www.youtube.com/c/ChannelName`
- `https://www.youtube.com/user/Username`

---

### 7. Downloading Multiple URLs at Once

Pass multiple URLs separated by spaces:

```bash
python downloader.py URL1 URL2 URL3
```

All URLs are queued and downloaded **sequentially**. A [summary report](#download-report) is printed when all downloads finish.

---

### 8. Parallel Downloads

Download multiple videos simultaneously with the `-p` / `--parallel` flag:

```bash
# Download 3 videos at the same time
python downloader.py URL1 URL2 URL3 -p 3
```

Each URL gets its own download thread.

---

### 9. Downloading Subtitles

Use the `-s` / `--subtitles` flag to download English subtitles alongside the video:

```bash
python downloader.py https://www.youtube.com/watch?v=VIDEO_ID -s
```

This downloads:
- **Manual subtitles** (uploaded by the creator) if available
- **Auto-generated subtitles** as a fallback

Subtitle language: English (`en`).

---

### 10. Using Cookies for Restricted Videos

Some videos require authentication — age-restricted, private, or members-only content. You can supply cookies in two ways:

#### Option A: From your browser (easiest)

```bash
python downloader.py URL -c chrome
python downloader.py URL -c firefox
python downloader.py URL -c edge
```

**Supported browsers:** `chrome`, `firefox`, `edge`, `brave`, `opera`, `chromium`, `safari`, `vivaldi`

> Your browser must be closed (or cookies may be locked) for this to work on some systems.

#### Option B: From a cookies.txt file

1. Install a browser extension like [Get cookies.txt LOCALLY](https://chromewebstore.google.com/detail/get-cookiestxt-locally/cclelndahbckbenkjhflpdbgdldlbecc).
2. Go to `youtube.com` and export your cookies.
3. Pass the exported file:

```bash
python downloader.py URL -c cookies.txt
```

---

### 11. Rate Limiting

Cap download speed with the `-r` / `--rate-limit` flag:

```bash
python downloader.py URL -r 5M     # Limit to 5 MB/s
python downloader.py URL -r 500K   # Limit to 500 KB/s
python downloader.py URL -r 2G     # Limit to 2 GB/s
```

Supported units: `K` (kilobytes), `M` (megabytes), `G` (gigabytes), `T` (terabytes).

---

### 12. Skipping Large Files

Skip any video larger than a specified size with `--max-filesize`:

```bash
python downloader.py URL --max-filesize 500M   # Skip videos over 500 MB
python downloader.py URL --max-filesize 2G     # Skip videos over 2 GB
```

Useful for playlists/channels where you want to avoid extremely large files.

---

### 13. Download Archive — Skip Already Downloaded

Use an archive file to track which videos you've already downloaded. On re-runs, those videos are automatically skipped:

```bash
python downloader.py URL -a archive.txt
```

This is especially useful for playlists and channels that get new videos over time:

```bash
# First run — downloads everything
python downloader.py https://www.youtube.com/@ChannelName -a archive.txt

# A week later — only downloads new videos added since last run
python downloader.py https://www.youtube.com/@ChannelName -a archive.txt
```

The archive file is a simple text file — each downloaded video's ID is saved on a line.

---

### 14. Custom Filename Template

Use yt-dlp's template syntax to customize output filenames with `-t` / `--template`:

```bash
python downloader.py URL -t "%(uploader)s - %(title)s.%(ext)s"
```

**Common template variables:**

| Variable | Description | Example output |
|---|---|---|
| `%(title)s` | Video title | `My Video` |
| `%(uploader)s` | Channel/uploader name | `My Channel` |
| `%(upload_date)s` | Upload date (YYYYMMDD) | `20250310` |
| `%(upload_date>%Y-%m-%d)s` | Upload date (formatted) | `2025-03-10` |
| `%(id)s` | Video ID | `dQw4w9WgXcQ` |
| `%(ext)s` | File extension | `mp4` |
| `%(playlist_index)s` | Position in playlist | `3` |
| `%(duration)s` | Duration in seconds | `212` |
| `%(resolution)s` | Video resolution | `1920x1080` |

**More examples:**
```bash
# Include upload date
python downloader.py URL -t "%(upload_date>%Y-%m-%d)s - %(title)s.%(ext)s"

# Include video ID for uniqueness
python downloader.py URL -t "%(title)s [%(id)s].%(ext)s"
```

For a full list of variables, see the [yt-dlp output template docs](https://github.com/yt-dlp/yt-dlp#output-template).

---

### 15. Simulate / Dry Run Mode

Preview video or playlist info **without downloading anything**:

```bash
python downloader.py URL --simulate
```

**For a single video**, this shows:
- Title, uploader, duration
- Estimated file size
- Top 5 available qualities
- Available subtitle languages

**For a playlist or channel**, this shows:
- Playlist/channel name and total video count
- A numbered list of all videos with their durations
- Total combined duration

---

### 16. Concurrent Fragment Downloads

Modern YouTube videos are delivered in fragments (DASH/HLS). Speed up downloads by fetching multiple fragments at once:

```bash
python downloader.py URL -f 8     # 8 concurrent fragments (default is 4)
python downloader.py URL -f 16    # 16 concurrent fragments
```

---

### 17. Logging to a File

Write all log output to a file for later review:

```bash
python downloader.py URL --log-file download.log
```

Logs are appended to the file with timestamps, so you can use the same log file across multiple runs.

---

### 18. Verbose / Debug Mode

Enable detailed debug output to troubleshoot issues:

```bash
python downloader.py URL -v
```

---

## CLI Reference

```
python downloader.py <URL> [URL2 URL3 ...] [options]
```

| Argument | Short | Default | Description |
|---|---|---|---|
| `URL` | | *(required)* | One or more YouTube URLs (video, playlist, or channel) |
| `--quality` | `-q` | `best` | Video quality: `best`, `1080`, `720`, or `audio` |
| `--output` | `-o` | `./downloads` | Download directory (created automatically) |
| `--subtitles` | `-s` | off | Download English subtitles (including auto-generated) |
| `--cookies` | `-c` | none | Browser name (`chrome`, `firefox`, `edge`, etc.) or path to `cookies.txt` |
| `--fragments` | `-f` | `4` | Concurrent fragment downloads per video |
| `--archive` | `-a` | none | Download archive file — skip already-downloaded videos |
| `--template` | `-t` | none | Custom filename template (yt-dlp syntax) |
| `--rate-limit` | `-r` | none | Download speed limit (e.g. `5M`, `500K`, `2G`) |
| `--max-filesize` | | none | Skip videos larger than this size (e.g. `500M`, `2G`) |
| `--parallel` | `-p` | `1` | Parallel video downloads for multi-URL mode |
| `--simulate` | | off | Dry-run mode — show info without downloading |
| `--log-file` | | none | Write timestamped logs to a file (append mode) |
| `--verbose` | `-v` | off | Enable debug-level logging |

---

## Download Report

When downloading multiple URLs, a summary report is printed after all downloads finish:

```
═══════════════════════════════════════════════════════════
  Download Report
═══════════════════════════════════════════════════════════
  ✓ Video Title One                           142.3 MB  02:15
  ✓ Video Title Two                            87.1 MB  01:03
  ✗ Video Title Three                         ERROR: Private video
  ⊘ Video Title Four                          SKIPPED: Already in archive
───────────────────────────────────────────────────────────
  Total: 4 | Success: 2 | Failed: 1 | Skipped: 1
  Total size: 229.4 MB | Total time: 03:18
═══════════════════════════════════════════════════════════
```

---

## Progress Bar

During downloads, a live progress bar updates in real time:

```
[████████████░░░░░░░░░░░░░]  48.3% | 24.1 MB/50.2 MB | 5.2 MB/s | ETA 00:05 | frag 12/25
```

For playlists, the current position is shown as a prefix:

```
[3/15] [██████████████░░░░░░░░░░░]  56.0% | 28.0 MB/50.0 MB | 4.8 MB/s | ETA 00:04
```

---

## Project Structure

```
youtube_downloader/
├── downloader.py        # CLI entry point — argument parsing, logging, and main()
├── downloader_core.py   # Core engine — VideoDownloader and DownloadQueue classes
├── progress.py          # Live progress bar rendering (ProgressTracker)
├── requirements.txt     # Python dependencies (yt-dlp)
├── downloads/           # Default download directory
└── README.md            # This file
```

---

## Examples

```bash
# Download a video in best quality
python downloader.py https://www.youtube.com/watch?v=VIDEO_ID

# Download a video in 720p to a custom folder
python downloader.py https://www.youtube.com/watch?v=VIDEO_ID -q 720 -o ~/Videos

# Download audio only as MP3
python downloader.py https://www.youtube.com/watch?v=VIDEO_ID -q audio

# Download a full playlist with subtitles
python downloader.py https://www.youtube.com/playlist?list=PLAYLIST_ID -s

# Download all videos from a channel, skip already downloaded
python downloader.py https://www.youtube.com/@ChannelName -a archive.txt

# Download 3 videos in parallel with rate limiting
python downloader.py URL1 URL2 URL3 -p 3 -r 10M

# Preview playlist info without downloading
python downloader.py https://www.youtube.com/playlist?list=PLAYLIST_ID --simulate

# Use Chrome cookies for age-restricted content
python downloader.py https://www.youtube.com/watch?v=VIDEO_ID -c chrome

# Full-featured command
python downloader.py URL -q 1080 -o ./videos -s -c firefox -f 8 -a archive.txt -r 5M --log-file log.txt
```

---

## Troubleshooting

| Problem | Solution |
|---|---|
| **"ffmpeg not found"** | Install ffmpeg and ensure it's on your system PATH. Run `ffmpeg -version` to verify. |
| **Age-restricted video fails** | Use cookies: `-c chrome` or provide a `cookies.txt` file. |
| **Video unavailable** | The video may be private, deleted, or region-locked. Try using cookies. |
| **Permission denied** | Make sure you have write access to the download directory. |
| **Slow downloads** | Increase fragment concurrency with `-f 8` or `-f 16`. |
| **Download keeps restarting** | The `.part` file may be corrupted — delete it and retry. |
| **Filename errors on Windows** | The tool sanitizes filenames automatically; report the edge case if it persists. |
| **Huge playlist uses too much RAM** | Playlists are processed lazily by default — this should not happen. |
| **Rate-limited by YouTube** | Use `-r 2M` to slow down, or add `--cookies` for authentication. |
| **Want to re-download a video** | Delete the entry from your archive file, or don't use `-a`. |
| **Interrupted download** | Just re-run the same command — downloads resume automatically. |

---

## License

This project is provided as-is for personal use. Please respect YouTube's Terms of Service and copyright laws when using this tool.
