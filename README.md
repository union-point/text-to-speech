# Azure Text to Speech

Convert Armenian, Russian, or US English text to MP3 with Azure Speech. Use a UTF-8 file, pass text on the command line, or paste it into the local web editor.

## Installation

Download or clone this repository, then run the examples from its root directory. Install these tools on Linux or macOS and make sure they are on your `PATH`:

- Python 3.11 or later
- FFmpeg with the `libmp3lame` encoder
- Pandoc 3 with Lua support, only for Markdown files

The project uses Python’s standard library and serves the web editor directly from the checkout.

## Azure configuration

If you don’t already have a project `.env`, copy the template from the repository root.

```sh
cp .env.example .env
chmod 600 .env
```

Open `.env` and fill in both values from your Azure Speech resource.

```dotenv
SPEECH_KEY=your-speech-key
SPEECH_REGION=your-resource-region
```

Both CLI modes and the web editor read `.env` beside `azure_tts.py`, regardless of the working directory. They use `~/.config/azure-tts/.env` only when the project file is absent. If the project file is incomplete or invalid, generation stops with an error. Shell environment variables are ignored for these two settings.

Git ignores `.env`. Keep your key private. Generating audio sends your input text to Azure Speech.

## Usage

### Convert a file

```sh
python3 azure_tts.py notes.txt
python3 azure_tts.py chapter.md --output chapter.mp3 --speed 1.2
```

The first command saves `notes.mp3` beside `notes.txt`. Both `.md` and `.markdown` files are converted to plain text for narration.

### Speak text from the command line

```sh
python3 azure_tts.py --text "Բարև աշխարհ։"
python3 azure_tts.py --text "Привет, мир!" --language ru --voice Dariya -o greeting.mp3
```

Direct text saves to `speech.mp3` in the current directory by default.

### Use the local web editor

```sh
python3 web.py
```

Open [the local editor](http://127.0.0.1:8000/), paste or type plain text, and click **Generate**. You can choose a language and voice before generating. Use **Play** if playback does not start automatically, and **Download MP3** to save the audio.

The server listens only on your machine. To use a different port, run `python3 web.py --port 8080` and open [the editor on port 8080](http://127.0.0.1:8080/). Press Ctrl+C to stop the server.

## CLI options

With `python3 azure_tts.py`, choose one of `FILE`, `--text TEXT`, or `--list-voices LANG`.

| Argument or option | Description |
| --- | --- |
| `FILE` | Read a UTF-8 `.txt`, `.md`, or `.markdown` file. |
| `-t TEXT`, `--text TEXT` | Speak plain text directly. |
| `--list-voices LANG` | Show the built-in voices for `en`, `hy`, or `ru`. |
| `-l LANG`, `--language LANG` | Use `auto` (default), `en` (English), `hy` (Armenian), or `ru` (Russian). |
| `-v VOICE`, `--voice VOICE` | Use a short name or full Azure voice ID for the selected language. |
| `-o PATH`, `--output PATH` | Save to a path ending in `.mp3`. |
| `-s SPEED`, `--speed SPEED` | Set the speech speed from `0.5` to `2` (default `1`). |
| `--dry-run` | Preview the voice, chunk count, estimated request size, and output path. |
| `-h`, `--help` | Show command help. |

Voice listing and dry runs work offline without Azure credentials.

```sh
python3 azure_tts.py --list-voices hy
python3 azure_tts.py --text "Hello, world!" --dry-run
```

## Notes

- Auto-detection picks one language and voice for the whole input. Enter the language explicitly for mixed-language or transliterated text. Input containing only digits or punctuation defaults to English.
- If the output file already exists, choose a new path with `-o`. The parent directory must exist.
- The project’s local budget counts up to 500,000 characters per UTC month, including SSML and retries. Check your Azure resource for total usage across machines and apps.

## Tests

Run `python3 -m unittest` with Pandoc, FFmpeg, and local sockets available. The tests mock Azure.
