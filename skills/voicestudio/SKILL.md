---
name: voicestudio
description: the task involves speech audio — text-to-speech, narration, voice cloning, voice design, transcription or dubbing
---

# VoiceStudio

Local AI voice app (TTS, voice clone, voice design, transcription). Its Electron
app runs a backend on http://127.0.0.1:3900 (env `OMNIVOICE_PORT` can move it);
the backend only exists while the app is open.

## Prefer the `voice` tool

- `voice` action `status` — is the backend up, is the app installed.
- `voice` action `start` — launches the app and waits for the backend (up to 120s).
- `voice` action `speak` - text-to-speech; saves audio to a file and returns its
  absolute `path`, `bytes` (size) and `audio_id`, never base64. `speak`, `transcribe` and
  `voices` auto-start the app when it is down.
- `voice` action `transcribe` — transcribe an audio file.
- `voice` action `voices` - list available voices.

Examples:

```json
{"action":"speak","text":"Hello Michael."}
{"action":"speak","text":"A short narration.","voice":"<ID returned by voices>","output":"voice/narration.wav"}
{"action":"transcribe","file":"voice/narration.wav","response_format":"verbose_json"}
```

The default output is `<workspace>/voice/<uuid>.wav`; relative `output` and
`file` paths resolve against the workspace. Explicit output paths overwrite an
existing file. Match the output extension to `format`: wav, mp3, opus, aac, flac,
or pcm. WAV avoids requiring ffmpeg for encoding. Speech text and instructions
are each limited to 4096 characters; speed is 0.25–4.0.

Verified against the installed backend's `api/routers/openai_compat.py`
`SpeechRequest`: model defaults to `omnivoice`, voice to `default`, speed to 1.0,
and response format to mp3. McCode intentionally requests wav instead. Use
`voices` to discover actual voice profile IDs rather than inventing names.
Transcription uses the backend's default model (`whisper-1`) unless specified;
json and verbose_json preserve structured results, text/srt/vtt return `text`.
First inference may require models to be installed/downloaded in VoiceStudio;
health readiness alone does not prove a model is loaded.

## Configuration and toolbar

Optional McCode config (these defaults require no config edit):

```json
{
  "voicestudio": {
    "url": "http://127.0.0.1:3900",
    "exe": "C:\\Users\\Michael\\AppData\\Local\\Programs\\VoiceStudio\\VoiceStudio.exe"
  }
}
```

`url` is the REST base URL, **not** `/mcp/`. If using another backend port, update
the URL to match; this setting does not change VoiceStudio's own port.
The native **VoiceStudio** toolbar button immediately follows **Crawler** and
launches/focuses the installed app. If missing, it displays the executable path
and official reinstall command; McCode never runs the installer automatically.
An unavailable backend triggers app startup and asynchronous polling for up to
120 seconds. On timeout, check the VoiceStudio startup screen/logs and URL,
then retry `status`. HTTP errors and unexpected Content-Types are reported
instead of saving error pages as audio.

## voicestudio MCP server

The app also exposes a FastMCP server at `http://127.0.0.1:3900/mcp/`. If needed,
register that HTTP URL in McCode as `voicestudio` and enable it with `mcp_enable` for tools the
`voice` tool does not cover: `clone_voice`, `list_personalities`, `list_languages`,
`check_health`, `list_voices`, `transcribe`. Avoid MCP `generate_speech`: it
returns the audio as base64 inline by default, which floods context - use `voice` `speak`
instead, which writes a file.

## Scripted use

OpenAI-compatible endpoints on the backend:

- `GET /health`
- `POST /v1/audio/speech` — JSON `{model, input, voice, instructions, response_format, speed, language, instruct, seed, ...}`; returns audio bytes with `X-Audio-Id` header.
- `POST /v1/audio/transcriptions` — multipart `file` (+ `model`, `language`, `response_format`: json|text|verbose_json|srt|vtt).
- `POST /v1/audio/translations`, `GET /v1/audio/voices`, `GET /v1/models`.

## Paths

- App: `%LOCALAPPDATA%\Programs\VoiceStudio\VoiceStudio.exe`
- Uninstaller: `%LOCALAPPDATA%\Programs\VoiceStudio\Uninstall VoiceStudio.exe`
- Backend source: `%LOCALAPPDATA%\Programs\VoiceStudio\resources\backend`
- Install/reinstall: `powershell -ep bypass -c "irm https://voicestudio.sh/install.ps1|iex"`

Do not uninstall, reinstall, or download models just to check integration status.
