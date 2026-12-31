# Zubda

Paste a YouTube link and choose Arabic or English. Zubda returns the transcript with timestamps, its translation, and a short summary whose every key point is tied to what was said.

*Zubda (زبدة) is Arabic for butter, and for the gist of a story.*

![A result: the word زبدة drawn from the video's speech, with key points marked on it](docs/images/result.png)

*In the picture: [The Chemical History of a Candle, lecture one](https://www.youtube.com/watch?v=6W0MHZ4jb4A) by engineerguy, [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/), summarised and translated by Zubda.*

## See it without installing anything

Double-click [`demo.html`](demo.html). It opens in your browser and holds Zubda's own page with two finished videos, one Arabic and one English, each summarised in both languages. You can read, search and download everything in them. Playing a video there opens YouTube at the right second, because YouTube does not play inside a page that is opened as a file. In the app it plays beside the summary.

The summaries in the demo were written by Qwen3 4B, a free AI model that ran on our old laptop. It also translated the Arabic lecture into English. The English lecture was put into Arabic by the app's offline translator, which does that better than so small a model. The laptop has no graphics card, so the times shown there are long. [You can run the same model](#a-free-ai-model-on-your-own-computer), or use a hosted one with a key. Without either, the app is much faster and its texts are simpler. The [test results](docs/TEST_RESULTS.md#quality-of-the-translations) compare the two.

To process other videos, start the app.

## Start it

Nothing has to be installed first. The start script fetches what is missing, Python included, and keeps it in this folder.

| What you need | |
|---|---|
| Computer | Windows 10 or 11 (64-bit, Intel or AMD), a Mac with an Apple chip and macOS 14 or newer, or 64-bit Linux |
| Memory | 8 GB, with 2 GB free |
| Disk | 3 GB: up to 0.8 GB for the app and 2.1 GB for the models |
| Internet | Yes, for YouTube and for the first start |
| Not needed | API key, payment, graphics card, Python, Node, ffmpeg |

**Windows.** Right-click the zip and choose *Extract All*. In the new folder, double-click `start.bat`, which Windows may show as just *start*. If Windows shows a blue warning, choose *More info*, then *Run anyway*. The first start took four and a half minutes on our old laptop. Then the browser opens by itself.

**macOS or Linux.** In a terminal, in this folder:

```bash
bash run.sh
```

**Docker**

```bash
docker compose up --build
```

On macOS, Linux and Docker, open http://localhost:8000 yourself.

The models that run on your computer are downloaded when they are first needed: 955 MB for speech and 485 MB for each direction of translation, so the first video takes longer. To fetch them beforehand, run `powershell -ExecutionPolicy Bypass -File run.ps1 setup` on Windows, or `bash run.sh setup`.

| If this happens | Do this |
|---|---|
| "Port 8000 is taken" | Zubda may already be running: open http://localhost:8000. Otherwise copy `.env.example` to `.env`, add the line `ZUBDA_PORT=8080`, and start again |
| The installation stops | Start it again. It needs pypi.org, and nuget.org (Windows) or github.com if Python is missing. Some company networks block them |
| A video with captions takes minutes | YouTube is refusing your address for the moment, so Zubda listens to the audio instead. The result page says so |
| You want to remove it | Delete this folder. The models are in `.cache/huggingface` in your user folder, which other programs may share |

We [tested this](docs/TEST_RESULTS.md#starting-it-on-a-computer-with-nothing-installed) on Windows 10 and Ubuntu 24.04, both without Python, and with Docker. We had no Mac to test on.

## Videos to try

Paste a link, or pick an example on the start page. [Test results](docs/TEST_RESULTS.md) has the times for all of them.

| Link | What it shows |
|---|---|
| https://www.youtube.com/watch?v=arj7oStGLkU | English talk with captions by people, 14 minutes |
| https://www.youtube.com/watch?v=lgyPlO5ydSU | Arabic talk with captions by people, 9 minutes |
| https://www.youtube.com/watch?v=foBHMKhSHu4 | Arabic talk with automatic captions only, 18 minutes |
| https://www.youtube.com/watch?v=dh0pJdgY6Lc | English talk without captions, 3 minutes |
| https://www.youtube.com/watch?v=r_Yrf3KmgdU | Arabic news report without captions, 3 minutes |
| https://www.youtube.com/watch?v=jGwO_UgTS7I | English lecture of 75 minutes |
| https://www.youtube.com/watch?v=6GI89f8TuCc | Arabic podcast of 75 minutes |
| https://www.youtube.com/watch?v=HLDiiaXmg5o | Arabic lecture, 3 minutes, also in `demo.html` |
| https://www.youtube.com/watch?v=6W0MHZ4jb4A | English lecture, 12 minutes, also in `demo.html` |
| https://www.youtube.com/watch?v=vw8WxcIoixY | Rain: nobody speaks, so there is no summary |
| https://www.youtube.com/watch?v=yZIXLfi8CZQ | A private video |
| https://www.youtube.com/watch?v=6SJNVb0GnPI | A removed video |

Only the two lectures in `demo.html` are in this repository as finished results, because their licence (CC BY) allows it. The words of the other videos belong to other people.

## Better texts with an AI model

Without an AI model, the summary is made of the speaker's own sentences, so it can't claim anything that wasn't said, but it reads like excerpts. The translation comes from a small offline model that copes with standard Arabic and often misreads dialect. One key replaces both, and so does a free model on your own computer.

Copy `.env.example` to `.env`, fill in what you have, and start Zubda again:

| Key | What it adds | Price |
|---|---|---|
| `ANTHROPIC_API_KEY` | AI-written summaries, and translation | Paid. About $0.06 to $0.90 per test video |
| `GEMINI_API_KEY` | Summaries, translation, and speech from the link alone | Free tier |
| `GROQ_API_KEY` | Summaries, translation, and fast speech recognition | Free tier of 8,000 tokens a minute and 30 minutes of speech an hour, so best for short videos |
| `COHERE_API_KEY` | The most accurate affordable Arabic speech recognition | Free key for tests, 1,000 requests a month |
| `SUPADATA_API_KEY` | Captions when YouTube refuses your machine | 100 videos a month free |
| `ZUBDA_OPENAI_BASE_URL` and `ZUBDA_OPENAI_MODEL` | Summaries and translation by a model you run yourself, as described below | Free, and slow without a graphics card |

In place of `ANTHROPIC_API_KEY` you can also sign in with [`ant auth login`](https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart).

Videos you processed without a key don't have to be transcribed again: ask for one a second time, and the model works from the saved transcript.

`.env` is ignored by Git, and there are no keys in this repository. The `doctor` command shows what is configured and which routes are ready.

### A free AI model on your own computer

This is how the texts in the demo were made. The model is [Qwen3 4B](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507) (Apache-2.0). It needs no account, 2.5 GB on the disk and about 3 GB of memory while it runs.

Download [llama.cpp](https://github.com/ggml-org/llama.cpp/releases) for your system and unpack it. On Windows we used `llama-b13793-bin-win-vulkan-x64.zip`. Put the file [`Qwen3-4B-Instruct-2507-Q4_K_M.gguf`](https://huggingface.co/unsloth/Qwen3-4B-Instruct-2507-GGUF/blob/main/Qwen3-4B-Instruct-2507-Q4_K_M.gguf) into the same folder. Then open a terminal in that folder (on Windows, PowerShell), start the model and leave the window open:

```bash
./llama-server -m Qwen3-4B-Instruct-2507-Q4_K_M.gguf -c 8192 -np 1 --cache-ram 0 --temp 0 --port 8090
```

Put these lines into `.env` and start Zubda again:

```bash
ZUBDA_OPENAI_BASE_URL=http://127.0.0.1:8090/v1
ZUBDA_OPENAI_MODEL=Qwen3-4B-Instruct-2507
ZUBDA_OPENAI_SMALL=true
```

The third line is for small models. This one writes good English but clumsy Arabic, and it loses track of a long text. With `ZUBDA_OPENAI_SMALL=true` it gets the text in short parts, and English becomes Arabic with the offline translator. Leave the line out if you run a larger model.

On a laptop without a graphics card of its own, add `-dev none -t 4` to the command: here the processor was faster than its built-in graphics. It is slow all the same. A 3-minute lecture took 9 to 12 minutes, and one of 12 minutes about 17. The [test results](docs/TEST_RESULTS.md#the-demo-lectures-with-an-ai-model) have the details.

## Use it

In the browser, try the examples under the link field. The map of routes below them has a switch for each one: turn a route off, run the same video again, and watch the next one take over. A run goes on when the page is reloaded or closed: open the same address again and it is there. If Zubda itself is closed in the middle of a long video, start that video again, and it goes on from the last part it finished.

In a terminal, for example with two routes switched off:

```powershell
powershell -ExecutionPolicy Bypass -File run.ps1 run "https://www.youtube.com/watch?v=arj7oStGLkU" --lang ar --without captions,ytdlp
```

```bash
bash run.sh run "https://www.youtube.com/watch?v=arj7oStGLkU" --lang ar --without captions,ytdlp
```

As a service: `POST /api/jobs` with `{"url": "...", "lang": "ar"}`, then follow `GET /api/jobs/{id}/events`. Interactive documentation is at http://localhost:8000/docs.

## How it works

1. **Look up the video.** Private, removed, age-restricted and missing videos stop here with an explanation, in under a second.
2. **Get the words.** Up to seven routes are tried in order until one returns text that passes a quality check.
3. **Translate** passage by passage, so every line keeps its time. If people have already translated the captions, theirs are used. A line is translated again if the translator cut it short, lost the sense of it, or dropped a "not". If that fails too, it stays in the original language.
4. **Summarise and check.** The model is asked for one key point from each stretch of the video, and must quote the transcript for it. Code finds the quote and takes the timestamp from it. It drops the point if the quote isn't there, if it states a number nobody said, or if it is in the wrong language. If fewer than four points are left, or one half of the video has none, the model is told what was wrong and asked once more.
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

| The brief asks for | State | Where |
|---|---|---|
| A YouTube link and an output language, English or Arabic | Done | Start page, `run` command, API |
| The source of the text | Done | Every result names it, and lists every route that was tried |
| Transcript with timestamps, and its translation | Done | Every result, also as SRT, VTT, text, Markdown and JSON |
| A short paragraph and 4–8 key points with timestamps | Done | Written by an AI model, as in `demo.html`. Without a key or a model of your own, they are the speaker's own sentences |
| Processing time and estimated cost of each run | Done | Next to every summary, and in detail under *How this ran* |
| At least two fallbacks that switch by themselves | Done, six | [Fallbacks](docs/TEST_RESULTS.md#fallbacks) |
| Videos longer than 60 minutes | Done | Two of 75 minutes in the [test results](docs/TEST_RESULTS.md) |
| Private, removed, inaccessible or speechless videos: a clear error and no invented summary | Done | [Five such videos](docs/TEST_RESULTS.md#videos-that-cant-be-summarised) |
| Videos processed before come back at once | Done | 1 to 15 milliseconds |
| Test on six videos: Arabic, English, with and without captions, over 60 minutes | Done | [16 videos](docs/TEST_RESULTS.md) |
| Paid providers with price, limits and benefit | Done | [PROVIDERS.md](docs/PROVIDERS.md), also as [PDF](docs/PROVIDERS.pdf) |
| No keys in the repository | Done | Keys go into `.env`, which Git ignores |
| How YouSumm works, evidence apart from assumptions | Partly | [Section 1](docs/ARCHITECTURE.md#1-how-yousumm-works), from 478 of its public pages and the store listings. We did not run the phone app |
| Architecture document with the other seven topics, 2–4 pages | Done | [ARCHITECTURE.md](docs/ARCHITECTURE.md), 3 pages as [PDF](docs/ARCHITECTURE.pdf) |
| Test results with time, cost and limitations | Done | [TEST_RESULTS.md](docs/TEST_RESULTS.md), also as [PDF](docs/TEST_RESULTS.pdf) |
| Actual time spent | Open | [Below](#time-spent) |

## Limits and assumptions

- **Downloading audio from YouTube is for demonstration only.** YouTube's terms forbid it without permission. The architecture document describes the routes we would use in production.
- **No real answer yet from the hosted services:** Supadata, Cohere, Groq, Gemini and Claude. No key was available. Their adapters follow the vendors' documentation, and a request with a made-up key reached every service and was refused as expected. Try them with your keys before relying on them.
- **AI-written summaries** need a key or a model of your own. The free one behind the demo is small, and it makes [mistakes](docs/TEST_RESULTS.md#quality-of-the-summaries) that no check of ours catches.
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
tools/             the measurements behind the documents (matrix, word_errors, monthly_cost), and make_demo
docs/              architecture, results and providers, each also as PDF, and the raw numbers in evidence/
```

```bash
pip install -r requirements.txt pytest pytest-asyncio respx ruff
cd backend && python -m pytest          # needs no key and no network
cd ../frontend && npm ci && npm test    # needs Node 22 or newer
npm run dev                             # interface on port 5173, talking to the server on 8000
npm run build                           # writes backend/zubda/static, which is committed
python ../tools/make_demo.py            # writes demo.html from the built interface and docs/samples
```

Built with [yt-dlp](https://github.com/yt-dlp/yt-dlp), [youtube-transcript-api](https://github.com/jdepoix/youtube-transcript-api), [Cohere Transcribe](https://cohere.com/blog/transcribe-2) (Apache-2.0), [OPUS-MT](https://github.com/Helsinki-NLP/OPUS-MT-train) (CC-BY-4.0), [faster-whisper](https://github.com/SYSTRAN/faster-whisper) and the [Readex Pro](https://github.com/ThomasJockin/readexpro) typeface (OFL).
