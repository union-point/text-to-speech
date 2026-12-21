#!/usr/bin/env python3
"""Convert text or a UTF-8 file to an Armenian, Russian or English MP3."""
import argparse
import datetime
import fcntl
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
from xml.sax.saxutils import escape

from voices import LANGUAGES, select_voice, voices_for

CONFIG = Path(__file__).resolve().with_name(".env")
FALLBACK_CONFIG = Path.home() / ".config/azure-tts/.env"
MONTHLY = 500_000


def log(message):
    print(message, file=sys.stderr, flush=True)


def credentials():
    for path, label in ((CONFIG, "project .env"), (FALLBACK_CONFIG, "~/.config/azure-tts/.env")):
        try:
            lines = path.read_text(encoding="utf-8-sig").splitlines()
            break
        except FileNotFoundError:
            continue
        except (OSError, UnicodeError):
            raise RuntimeError(f"Could not read {label}. Check permissions and UTF-8 encoding.") from None
    else:
        raise RuntimeError("Set SPEECH_KEY and SPEECH_REGION in the project .env or ~/.config/azure-tts/.env.")

    values = {}
    for line in lines:
        name, _, value = line.strip().removeprefix("export ").partition("=")
        if name.strip() in ("SPEECH_KEY", "SPEECH_REGION"):
            values[name.strip()] = re.split(r"\s+#", value)[0].strip().strip("'\"")
    key = values.get("SPEECH_KEY", "")
    region = values.get("SPEECH_REGION", "")
    if not re.fullmatch(r"[!-~]+", key) or not re.fullmatch(r"[a-z0-9-]+", region):
        raise RuntimeError(f"Check SPEECH_KEY and SPEECH_REGION in {label}.")
    return key, region


def read_text(path):
    text = path.read_text(encoding="utf-8-sig")
    if path.suffix.lower() in (".md", ".markdown"):
        if not shutil.which("pandoc"):
            raise RuntimeError("Pandoc is required for Markdown files.")
        result = subprocess.run(
            ["pandoc", "--from=commonmark_x", "--to=plain", "--wrap=none",
             "--lua-filter", str(Path(__file__).with_name("narration.lua"))],
            input=text, capture_output=True, encoding="utf-8")
        if result.returncode:
            raise RuntimeError("Pandoc could not convert the Markdown.")
        text = result.stdout
    elif path.suffix.lower() != ".txt":
        raise RuntimeError("Expected a .md, .markdown or .txt file.")
    return clean_text(text)


def clean_text(text):
    text = re.sub(r"[\x00-\x08\x0b-\x0c\x0e-\x1f\ufffe\uffff]", " ", text).strip()
    if not text:
        raise RuntimeError("No text to speak.")
    return text


def chunks(text, limit):
    start = 0
    while len(text) - start > limit:
        end = start + limit
        for pattern in (r"\n\s*\n", r"[։.!?…]\s+|\n", r"\s+"):
            matches = list(re.finditer(pattern, text[start + limit // 2:end]))
            if matches:
                end = start + limit // 2 + matches[-1].end()
                break
        if part := text[start:end].strip():
            yield part
        start = end
    if part := text[start:].strip():
        yield part


def ssml(part, speed, voice=None):
    voice = voice or select_voice(part)
    locale = voice.rsplit("-", 1)[0]
    return ('<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" '
            f'xml:lang="{locale}"><voice name="{voice}">'
            f'<prosody rate="{speed:g}">{escape(part)}</prosody></voice></speak>')


class Budget:
    """Keep local processes within the F0 request and monthly character limits."""
    def __init__(self):
        root = Path(os.getenv("XDG_STATE_HOME") or Path.home() / ".local/state") / "azure-tts"
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.path = root / "usage.json"
        self.lock = root / "usage.lock"

    def check(self, count, reserve=False):
        with self.lock.open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            state = json.loads(self.path.read_text()) if self.path.exists() else {}
            month = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m")
            used = state.get("used", 0) if state.get("month") == month else 0
            if used + count > MONTHLY:
                raise RuntimeError("Local F0 monthly character budget exceeded.")
            if reserve:
                delay = state.get("last", 0) + 3.1 - time.time()
                if delay > 0:
                    time.sleep(min(delay, 60))
                tmp = self.path.with_suffix(".tmp")
                tmp.write_text(json.dumps(dict(month=month, used=used + count, last=time.time())))
                tmp.replace(self.path)


def synthesize(body, auth, budget):
    key, region = auth
    headers = {"Ocp-Apim-Subscription-Key": key, "Content-Type": "application/ssml+xml",
               "X-Microsoft-OutputFormat": "raw-24khz-16bit-mono-pcm", "User-Agent": "azure-tts"}
    for attempt in range(5):
        budget.check(len(body), reserve=True)
        conn = http.client.HTTPSConnection(f"{region}.tts.speech.microsoft.com", timeout=90)
        try:
            conn.request("POST", "/cognitiveservices/v1", body.encode(), headers)
            response = conn.getresponse()
            status = response.status
            if status == 200:
                data = response.read()
                if not data or len(data) % 2:
                    raise RuntimeError("Invalid audio returned by Azure.")
                if len(data) >= 599 * 48000:
                    raise RuntimeError("Audio reached Azure's duration limit. Try a faster speed.")
                return data
            retry = response.getheader("Retry-After", "")
        except (OSError, http.client.HTTPException, ValueError):
            raise RuntimeError("Azure connection failed. Check network and Speech configuration.") from None
        finally:
            conn.close()
        if status not in (429, 500, 502, 503, 504) or attempt == 4:
            raise RuntimeError(f"Azure HTTP {status}. Check Speech configuration and quota.")
        delay = max(4 * 2**attempt, int(retry) if retry.isdecimal() else 0)
        log(f"Azure HTTP {status}. Retrying in {delay}s.")
        time.sleep(delay)


def plan(text, language="auto", voice=None, speed=1):
    text = clean_text(text)
    if not 0.5 <= speed <= 2:
        raise ValueError("speed must be between 0.5 and 2")
    if len(text) > MONTHLY:
        raise ValueError("input exceeds the F0 monthly allowance")
    selected = select_voice(text, language, voice)
    parts = [ssml(p, speed, selected) for p in chunks(text, int(2400 * min(speed, 1)))]
    estimate = sum(map(len, parts))
    log(f"{selected} at {speed:g}x | {len(text):,} characters | {len(parts)} chunks | "
        f"{estimate:,} including SSML")
    if estimate > MONTHLY:
        raise ValueError("request exceeds the local F0 budget")
    return parts


def convert(parts, output):
    if output.exists():
        raise ValueError("output exists, choose another path with -o")
    if not shutil.which("ffmpeg"):
        raise RuntimeError("FFmpeg with libmp3lame is required")
    auth = credentials()
    budget = Budget()
    budget.check(sum(map(len, parts)))
    with tempfile.TemporaryDirectory(dir=output.parent) as directory:
        target = Path(directory) / "audio.mp3"
        command = ["ffmpeg", "-v", "error", "-f", "s16le", "-ar", "24000", "-ac", "1",
                   "-i", "pipe:0", "-codec:a", "libmp3lame", "-b:a", "64k", str(target)]
        with subprocess.Popen(command, stdin=subprocess.PIPE) as encoder:
            try:
                for index, body in enumerate(parts, 1):
                    log(f"Generating {index}/{len(parts)}")
                    encoder.stdin.write(synthesize(body, auth, budget))
            finally:
                encoder.stdin.close()
        if encoder.returncode or not target.stat().st_size:
            raise RuntimeError("FFmpeg encoding failed.")
        os.link(target, output)
    log(f"Saved {output}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("input", nargs="?", type=Path, help="UTF-8 .txt, .md or .markdown file")
    mode.add_argument("-t", "--text", help="speak this text directly")
    mode.add_argument("--list-voices", choices=LANGUAGES, metavar="LANG",
                      help="list supported voices for en, hy or ru")
    parser.add_argument("-l", "--language", choices=["auto", *LANGUAGES], default="auto")
    parser.add_argument("-v", "--voice", help="voice name or full Azure identifier")
    parser.add_argument("-o", "--output", type=Path, help="default: INPUT.mp3 or speech.mp3")
    parser.add_argument("-s", "--speed", type=float, default=1, help="speed multiplier (0.5 to 2, default 1)")
    parser.add_argument("--dry-run", action="store_true", help="preview without contacting Azure")
    args = parser.parse_args()
    if args.list_voices:
        for index, (name, identifier) in enumerate(voices_for(args.list_voices).items()):
            print(f"{name}  {identifier}" + (" (default)" if index == 0 else ""))
        return
    output = args.output or (args.input.with_suffix(".mp3") if args.input else Path("speech.mp3"))
    if output.suffix.lower() != ".mp3":
        parser.error("output must end in .mp3")
    try:
        text = read_text(args.input) if args.input else args.text
        parts = plan(text, args.language, args.voice, args.speed)
        if args.dry_run:
            log(f"Planned output {output}")
        else:
            convert(parts, output)
    except ValueError as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
    except UnicodeError:
        sys.exit("Error reading UTF-8 text.")
    except (OSError, RuntimeError, ValueError) as exc:
        sys.exit(f"Error: {exc}")
