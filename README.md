# text-to-speech

Generate an MP3 from a file, a command-line string, or the local web editor.
All three use the same Azure Speech and FFmpeg pipeline.

## Setup

Use Python 3.11+ on Linux or macOS, FFmpeg with libmp3lame, and an Azure Speech
resource. Install Pandoc 3 with Lua support for Markdown input. No pip packages
or frontend build are required.

Set `SPEECH_KEY` and `SPEECH_REGION` in your environment or put these two lines
in `~/.config/azure-tts/.env`, replacing the example values.

```dotenv
SPEECH_KEY=your-speech-key
SPEECH_REGION=your-resource-region
```

Environment variables take precedence. Keep your key private. Generation sends
the text to Azure. Voice listing and dry runs work offline without credentials.

## Command line

```sh
python3 azure_tts.py notes.md
python3 azure_tts.py chapter.txt --output chapter-1.mp3 --speed 1.2
python3 azure_tts.py --text "Բարև աշխարհ։"
python3 azure_tts.py --text "Привет, мир!" --voice Dariya -o greeting.mp3
python3 azure_tts.py --text "123" --language en --voice en-US-JennyNeural -o numbers.mp3
python3 azure_tts.py --list-voices hy
python3 azure_tts.py notes.md --dry-run
```

File input writes beside the source with the extension changed to `.mp3`.
Direct text writes to `speech.mp3`. Use `-o` to choose a different path.
Existing files are never overwritten. Speed ranges from 0.5 to 2 and defaults
to 1. Use `--dry-run` to check the voice, chunk count and estimated request size.

UTF-8 `.txt`, direct text and web input are plain text. For `.md` and
`.markdown` files, Pandoc reads extended CommonMark. The narration keeps
headings, link labels, image descriptions, code and table contents. It removes
formatting, bullet markers and horizontal rules, and separates table cells
with commas. Formulas and units are left to the selected voice to pronounce.

## Languages and voices

| Language | Flag | Default voice |
| --- | --- | --- |
| Armenian | `-l hy` | Anahit |
| Russian | `-l ru` | Svetlana |
| English (US) | `-l en` | Jenny |

The default `--language auto` counts Armenian, Russian Cyrillic and English
Latin letters across the whole input. One voice reads the entire document.
Ties favor English, then Armenian, then Russian. Numbers alone default to
English. Select a language manually for ambiguous or transliterated input.

Use `--list-voices en`, `--list-voices hy` or `--list-voices ru` for the
built-in catalog of supported [Azure voices](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/language-support?tabs=tts).
Pass either the short name or the full identifier to `--voice`. The voice must
match the selected or detected language. The catalog is stored in `voices.py`
and does not query your region.

## Web editor

```sh
python3 web.py
```

Open [the local editor](http://127.0.0.1:8000/). Use `--port 8080` to change
the port. Type or paste text, optionally choose a language and voice, then
click **Generate**. Playback starts automatically. If your browser blocks it,
press **Play**. Use **Download MP3** to save the result before closing the tab.

The server listens on loopback only. It removes its temporary MP3 after
sending it to the browser. Press Ctrl+C in the terminal to stop the server.

## Quota and tests

The local budget tracks up to 500,000 characters per UTC month, counting
SSML and retries, under `~/.local/state/azure-tts` or `$XDG_STATE_HOME/azure-tts`.
It cannot account for other machines or apps using the same Azure resource.

Run `python3 -m unittest` with Pandoc, FFmpeg and local sockets available.
The tests mock Azure and use temporary directories for state and audio.
