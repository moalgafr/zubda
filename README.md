# Zubda

Zubda turns a YouTube video into a transcript with timestamps, a translation and a summary, in Arabic or English. Every key point is tied to the words spoken in the video.

*Zubda (زبدة) is Arabic for butter, and for the gist of a story.*

![A result: the word زبدة drawn from the video's speech, with key points marked on it](docs/images/result.png)

*[The Chemical History of a Candle, lecture one](https://www.youtube.com/watch?v=6W0MHZ4jb4A) by engineerguy, [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/), summarised and translated by Zubda.*

## Demo

Download [`demo.html`](demo.html) and open it in a browser. It contains an Arabic and an English video, each summarised in both languages.

## Setup

Clone the repository, or download the ZIP and unpack it. No API key is needed, and the scripts install what is missing.

| System | Start |
|---|---|
| Windows 10 or 11 (Intel or AMD) | Double-click `start.bat`. If a warning appears, choose *More info*, then *Run anyway* |
| macOS 14 or newer (Apple chip), 64-bit Linux | Run `bash run.sh`, then open http://localhost:8000 |
| Docker | Run `docker compose up --build`, then open http://localhost:8000 |

Zubda needs 8 GB of memory and 3 GB of disk space. The first start takes about five minutes, and the first video downloads the models (up to 2.1 GB).

## Usage

Paste a link, choose a language and press *Summarise*. Some videos to try:

| Video | Case |
|---|---|
| https://www.youtube.com/watch?v=arj7oStGLkU | English with captions, 14 minutes |
| https://www.youtube.com/watch?v=lgyPlO5ydSU | Arabic with captions, 9 minutes |
| https://www.youtube.com/watch?v=dh0pJdgY6Lc | English without captions, 3 minutes |
| https://www.youtube.com/watch?v=r_Yrf3KmgdU | Arabic without captions, 3 minutes |
| https://www.youtube.com/watch?v=jGwO_UgTS7I | English lecture, 75 minutes |
| https://www.youtube.com/watch?v=yZIXLfi8CZQ | Private video, ends with an error message |

To see a fallback, switch off a route on the start page, or in a terminal (on Windows, `powershell -ExecutionPolicy Bypass -File run.ps1` replaces `bash run.sh`):

```bash
bash run.sh run "https://www.youtube.com/watch?v=arj7oStGLkU" --lang ar --without captions,ytdlp
```

## How it works

1. **Look up the video.** Private, removed and age-restricted videos end here with the reason.
2. **Get the transcript.** Three routes are free: YouTube's captions, yt-dlp and a local speech model. Four need a key: Supadata, Cohere, Groq and Gemini. When one fails, the next takes over automatically.
3. **Translate** passage by passage, so every line keeps its timestamp.
4. **Summarise** in a paragraph and 4 to 8 key points. A point that doesn't quote the transcript is dropped.
5. **Save.** A repeated request is answered in milliseconds.

Each result shows the source of the text, the processing time and the cost.

The default models are free and run locally: Cohere Transcribe Nano for speech and OPUS-MT for translation. The key points are then the speaker's own sentences. An AI model can write them instead, as in the demo. [`.env.example`](.env.example) explains how to connect one.

## Documentation

- [Architecture](docs/ARCHITECTURE.md): the design for 500 videos a day, YouSumm's workflow, cost, risks and timeline
- [Test results](docs/TEST_RESULTS.md): 16 videos with processing time, cost and accuracy
- [Paid services](docs/PROVIDERS.md): prices, limits and recommendations

Time spent on the assignment: 3 working days.

## Limitations

- YouTube's terms forbid downloading audio. Zubda does it for demonstration only. [Production works differently](docs/ARCHITECTURE.md#4-videos-without-captions).
- The hosted services are connected, but not tested with real keys.
- The free models translate Arabic dialect poorly, and some [mistakes](docs/TEST_RESULTS.md#summary-quality) pass the checks.
- Without captions, or when YouTube refuses them, Zubda transcribes the audio. On a laptop from 2017 this takes a quarter to half of the video's length.
- macOS is not tested.
- Assumptions: one user at a time, and results may be kept for 30 days.

## Development

The pipeline is in `backend/zubda` (Python), the interface in `frontend/src` (React) and the measuring tools in `tools`.

```bash
pip install -r requirements.txt pytest pytest-asyncio respx
cd backend && python -m pytest          # needs no key and no network
cd ../frontend && npm ci && npm test    # needs Node 22 or newer
npm run build                           # updates backend/zubda/static
```

Built with [yt-dlp](https://github.com/yt-dlp/yt-dlp), [youtube-transcript-api](https://github.com/jdepoix/youtube-transcript-api), [Cohere Transcribe](https://cohere.com/blog/transcribe-2) (Apache-2.0), [OPUS-MT](https://github.com/Helsinki-NLP/OPUS-MT-train) (CC-BY-4.0), [faster-whisper](https://github.com/SYSTRAN/faster-whisper) and the [Readex Pro](https://github.com/ThomasJockin/readexpro) typeface (OFL).
