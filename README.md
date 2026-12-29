# Zubda

Paste a YouTube link and choose Arabic or English. Zubda returns the transcript with timestamps, its translation, and a short summary whose every key point is tied to what was said.

*Zubda (زبدة) is Arabic for butter, and for the gist of a story.*

![A result: the word زبدة drawn from the video's speech, with key points marked on it](docs/images/result.png)

*In the picture: [The Chemical History of a Candle, lecture one](https://www.youtube.com/watch?v=6W0MHZ4jb4A) by engineerguy, [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/), transcribed and translated on a laptop without any key.*

## Start it

You need Python 3.11 or newer. You don't need an API key, Node or ffmpeg.

**Windows**

```powershell
powershell -ExecutionPolicy Bypass -File run.ps1
```

**macOS or Linux**

```bash
./run.sh
```

**Docker** (written but not built yet, because no Docker engine was available)

```bash
docker compose up --build
```

Then open http://localhost:8000. The first start installs about 550 MB of packages. The models that run on your computer are downloaded when they are first needed: 955 MB for speech, 485 MB for each direction of translation. To fetch everything in advance, add `setup` to the start command, for example `./run.sh setup`.

## Add a key for better summaries

Without a key, the summary is made of the speaker's own sentences, so it can't claim anything that wasn't said, but it reads like excerpts. The translation comes from a small offline model that copes with standard Arabic and often misreads dialect. One key replaces both.

Copy `.env.example` to `.env` and fill in what you have:

| Key | What it adds | Price |
|---|---|---|
| `ANTHROPIC_API_KEY` | AI-written summaries, and translation | Paid. About $0.06 to $0.90 per test video |
| `GEMINI_API_KEY` | Summaries, translation, and speech from the link alone | Free tier |
| `GROQ_API_KEY` | Summaries, translation, and fast speech recognition | Free tier of 8,000 tokens a minute, so long videos wait in between |
| `COHERE_API_KEY` | The most accurate affordable Arabic speech recognition | Free trial key |
| `SUPADATA_API_KEY` | Captions when YouTube refuses your machine | 100 videos a month free |
| `ZUBDA_OPENAI_BASE_URL` and `ZUBDA_OPENAI_MODEL` | Summaries and translation by a model you run yourself, for example with Ollama | Free, and slow without a graphics card |

In place of `ANTHROPIC_API_KEY` you can also sign in with [`ant auth login`](https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart).

Videos you processed without a key don't have to be transcribed again: ask for one a second time, and the model works from the saved transcript.

`.env` is ignored by Git, and there are no keys in this repository. `./run.sh doctor` shows what is configured and which route comes next.

## Use it

In the browser, try the examples under the link field. The map of routes below them has a switch for each one: turn a route off, run the same video again, and watch the next one take over.

In a terminal:

```bash
./run.sh run "https://www.youtube.com/watch?v=dh0pJdgY6Lc" --lang ar
./run.sh run "https://www.youtube.com/watch?v=arj7oStGLkU" --lang ar --without captions,ytdlp
```

As a service: `POST /api/jobs` with `{"url": "...", "lang": "ar"}`, then follow `GET /api/jobs/{id}/events`. Interactive documentation is at http://localhost:8000/docs.

## How it works

1. **Look up the video.** Private, removed, age-restricted and missing videos stop here with an explanation, in under a second.
2. **Get the words.** Up to seven routes are tried in order until one returns text that passes a quality check.
3. **Translate** passage by passage, so every line keeps its time. If people have already translated the captions, theirs are used.
4. **Summarise and check.** The model must quote the transcript for each key point. Code finds the quote, takes the timestamp from it, and drops the point if the quote isn't there.
5. **Save.** The same video opens in milliseconds next time.

| Order | Route | Needs | Used when |
|---|---|---|---|
| 1 | YouTube captions | nothing | Always tried first. Human captions before automatic ones |
| 2 | yt-dlp captions | nothing | The first route fails for a reason other than a refusal |
| 3 | Supadata | key | YouTube refuses this machine |
| 4 | Cohere Transcribe | key | There are no captions |
| 5 | Groq Whisper | key | Last for Arabic, where Whisper is weak |
| 6 | Gemini, from the link | key | The audio can't be downloaded |
| 7 | Speech recognition on this computer | nothing | Nothing above worked. No quota, no cost |

A service that refuses us is left alone for 15 minutes, then for twice as long each time. The interface shows each attempt and the reason for it.

## What was asked for, and where it is

| Asked for | Where |
|---|---|
| Source code and setup | This page, [`backend/`](backend), [`frontend/`](frontend) |
| Architecture document | [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), also as [PDF](docs/ARCHITECTURE.pdf) |
| Test results with time, cost and limitations | [docs/TEST_RESULTS.md](docs/TEST_RESULTS.md) |
| Complete sample outputs, unedited | [docs/samples/](docs/samples) |
| Paid providers with pricing and reasons | [docs/PROVIDERS.md](docs/PROVIDERS.md) |
| Actual time spent | [Below](#time-spent) |

## Limits and assumptions

- **Downloading audio from YouTube is for demonstration only.** YouTube's terms forbid it without permission. The architecture document describes the routes we would use in production.
- **Not tested against live services:** Supadata, Cohere, Groq, Gemini and Claude. No keys were available, so their adapters were written from the vendors' documentation, and their tests replay the response formats described there. Try them with your keys before relying on them.
- **Written summaries** were tried on real videos only with a small open model, which was good enough to test the checks but not to judge quality. The summaries in the test results come from the offline method.
- **Dialect.** Offline translation is usable for standard Arabic and poor for dialect, Egyptian above all.
- **Speed.** Speech recognition on an old two-core laptop takes between a quarter and half of the video's length, and one video is recognised at a time.
- **YouTube may refuse you.** During testing it refused a home connection several times, once for more than an hour. Zubda then listens to the audio instead, which takes longer.
- **Languages.** Any spoken language is accepted if it has captions or Whisper knows it. Offline translation covers only Arabic and English.
- **Assumed:** one user at a time, results may be kept for 30 days, and live streams are handled once they have ended.

## Time spent

> **To be filled in by the candidate:** ___ hours.

## Working on the code

```
backend/zubda/     the pipeline: youtube, router, sources/, quality, translate, summarize, verify, api
backend/tests/     tests, with no network access
frontend/src/      the interface (React, TypeScript). stroke/ draws the word as a timeline
tools/             the measurements behind the documents: matrix, word_errors, monthly_cost
docs/              architecture, results, providers, and the raw numbers in evidence/
```

```bash
pip install -r requirements.txt pytest pytest-asyncio respx ruff
cd backend && python -m pytest          # about a minute
cd frontend && npm ci && npm test       # needs Node 22 or newer
npm run dev                             # interface on port 5173, talking to the server on 8000
npm run build                           # writes backend/zubda/static, which is committed
```

Built with [yt-dlp](https://github.com/yt-dlp/yt-dlp), [youtube-transcript-api](https://github.com/jdepoix/youtube-transcript-api), [Cohere Transcribe](https://cohere.com/blog/transcribe-2) (Apache-2.0), [OPUS-MT](https://github.com/Helsinki-NLP/OPUS-MT-train) (CC-BY-4.0), [faster-whisper](https://github.com/SYSTRAN/faster-whisper) and the [Readex Pro](https://github.com/ThomasJockin/readexpro) typeface (OFL).
