# Zubda

Zubda turns a YouTube video into a transcript with timestamps, a translation and a summary, in Arabic or English. Every key point is tied to the words spoken in the video.

*Zubda (زبدة) is Arabic for butter, and for the gist of a story.*

![A result: the word زبدة drawn from the video's speech, with key points marked on it](docs/images/result.png)

*[The Chemical History of a Candle, lecture one](https://www.youtube.com/watch?v=6W0MHZ4jb4A) by engineerguy, [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/), summarised and translated by Zubda.*

## Demo

Download [`demo.html`](demo.html) and open it in a browser. Nothing has to be installed.

## Setup

Clone or download the repository. No API key is needed, and the scripts install what is missing.

| System | Start |
|---|---|
| Windows 10 or 11 (Intel or AMD) | Double-click `start.bat`. If a warning appears, choose *More info*, then *Run anyway* |
| macOS 14 or newer (Apple chip), 64-bit Linux | Run `bash run.sh`, then open http://localhost:8000 |
| Docker | Run `docker compose up --build`, then open http://localhost:8000 |

Zubda needs 8 GB of memory and 3 GB of disk space. The first start takes about five minutes, and the first video downloads the models (up to 2.1 GB).

## Usage

Paste a link, choose a language and press *Summarise*. The start page offers example videos, and a switch for every route to see a fallback at work.

## How it works

1. **Look up the video.** Private and removed videos stop here, with the reason.
2. **Get the transcript** from YouTube's captions, yt-dlp, Supadata, Cohere, Groq, Gemini or a local speech model. When one route fails, the next takes over.
3. **Translate** passage by passage, so every line keeps its timestamp.
4. **Summarise** in a paragraph and 4 to 8 key points. A point that doesn't quote the transcript is dropped.
5. **Save** the result with its source, processing time and cost. The same request again takes milliseconds.

By default everything is free, the models run locally, and the key points are the speaker's own sentences. [`.env.example`](.env.example) adds the hosted services, or an AI model that writes the key points, as in the demo.

## Documentation

- [Architecture](docs/ARCHITECTURE.md): 500 videos a day, YouSumm's workflow, cost, risks and timeline
- [Paid services](docs/ARCHITECTURE.md#5-paid-services): none is required, four are recommended for production
- [Test results](docs/TEST_RESULTS.md): 16 videos with time, cost, accuracy and limitations

Time spent on the assignment: 3 working days.

## Limitations

- YouTube's terms forbid downloading audio. Zubda does it for demonstration only, and [production works differently](docs/ARCHITECTURE.md#4-videos-without-captions).
- Without captions, a run takes a quarter to half of the video's length on a laptop from 2017.
- The free models translate Arabic dialect poorly.
- Not tested: the hosted services with real keys, and macOS.
- Assumptions: one user at a time, and results may be kept for 30 days.

## Development

The pipeline is in `backend/zubda` (Python), the interface in `frontend/src` (React).

```bash
pip install -r requirements.txt pytest pytest-asyncio respx
cd backend && python -m pytest          # needs no key and no network
cd ../frontend && npm ci && npm test    # needs Node 22 or newer
npm run build                           # updates backend/zubda/static
```

Built with [yt-dlp](https://github.com/yt-dlp/yt-dlp), [youtube-transcript-api](https://github.com/jdepoix/youtube-transcript-api), [Cohere Transcribe](https://cohere.com/blog/transcribe-2) (Apache-2.0), [OPUS-MT](https://github.com/Helsinki-NLP/OPUS-MT-train) (CC-BY-4.0), [faster-whisper](https://github.com/SYSTRAN/faster-whisper) and the [Readex Pro](https://github.com/ThomasJockin/readexpro) typeface (OFL).
