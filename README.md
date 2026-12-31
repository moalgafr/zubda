# Zubda

Paste a YouTube link and choose Arabic or English. You get the transcript with timestamps, a translation and a short summary. Every key point is tied to what was said in the video.

*Zubda (زبدة) is Arabic for butter, and for the gist of a story.*

![A result: the word زبدة drawn from the video's speech, with key points marked on it](docs/images/result.png)

*Picture: [The Chemical History of a Candle, lecture one](https://www.youtube.com/watch?v=6W0MHZ4jb4A) by engineerguy, [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/), summarised and translated by Zubda.*

## See it without installing anything

Double-click [`demo.html`](demo.html). It shows two finished videos, one Arabic and one English, each in both languages.

## Start it

You need no API key, and nothing has to be installed first.

| Computer | What to do |
|---|---|
| Windows 10 or 11 (Intel or AMD) | Right-click the zip and choose *Extract All*. In the new folder, double-click `start.bat`. If a blue warning appears, choose *More info*, then *Run anyway* |
| Mac with an Apple chip (macOS 14 or newer), or 64-bit Linux | Run `bash run.sh` in this folder, then open http://localhost:8000 |
| Docker | Run `docker compose up --build` in this folder, then open http://localhost:8000 |

It needs 8 GB of memory, 3 GB of disk space and the internet. The first start takes about five minutes. The first video takes longer too, because the speech and translation models (up to 2.1 GB) are downloaded once.

## Use it

Choose an example on the start page, or paste one of these links:

| Link | What it shows |
|---|---|
| https://www.youtube.com/watch?v=arj7oStGLkU | English with captions, 14 minutes |
| https://www.youtube.com/watch?v=lgyPlO5ydSU | Arabic with captions, 9 minutes |
| https://www.youtube.com/watch?v=dh0pJdgY6Lc | English without captions, 3 minutes |
| https://www.youtube.com/watch?v=r_Yrf3KmgdU | Arabic without captions, 3 minutes |
| https://www.youtube.com/watch?v=jGwO_UgTS7I | English, 75 minutes |
| https://www.youtube.com/watch?v=yZIXLfi8CZQ | A private video: a clear message and no summary |

To watch a fallback, switch a route off on the start page and run the video again. Or use a terminal (on Windows, `powershell -ExecutionPolicy Bypass -File run.ps1` in place of `bash run.sh`):

```bash
bash run.sh run "https://www.youtube.com/watch?v=arj7oStGLkU" --lang ar --without captions,ytdlp
```

## How it works

1. **Look up the video.** Private, removed and age-restricted videos stop here, with the reason.
2. **Get the words.** First YouTube's captions. If there are none, or YouTube refuses, our speech model listens to the video.
3. **Translate** part by part, so every line keeps its time.
4. **Summarise and check.** Every key point must quote the transcript. Code looks for the quote and drops the point if nobody said it.
5. **Save.** The same video opens in milliseconds next time.

It all runs on your computer with free models: Cohere Transcribe Nano listens, OPUS-MT translates, and the key points are the speaker's own sentences.

## Better summaries

Two ways, both optional. Copy `.env.example` to `.env` first, and start Zubda again when you are done.

### A free AI model on your own computer

This is how we made the summaries in the demo. Put [llama.cpp](https://github.com/ggml-org/llama.cpp/releases) (on Windows, the file ending in `win-vulkan-x64.zip`, unpacked) and [the model Qwen3 4B](https://huggingface.co/unsloth/Qwen3-4B-Instruct-2507-GGUF/blob/main/Qwen3-4B-Instruct-2507-Q4_K_M.gguf) (2.5 GB) into one folder. Open a terminal there, start the model, and leave the window open:

```bash
./llama-server -m Qwen3-4B-Instruct-2507-Q4_K_M.gguf -c 8192 -np 1 --cache-ram 0 --temp 0 --port 8090
```

In `.env`, remove the `# ` from the last three lines. Without a graphics card, add `-dev none -t 4` to the command. A 3-minute lecture then takes 9 to 12 minutes.

### Keys for paid services

Fill in what you have: Gemini or Groq (write, translate and listen), Cohere (better at Arabic speech), Supadata (captions when YouTube refuses). The file says where to get each key.

## What was asked for, and where it is

| Asked for | Answer |
|---|---|
| Text source, transcript, translation, summary with 4–8 key points, time and cost | In every result |
| At least two automatic fallbacks | Six, and two of them need no key |
| Videos over 60 minutes | Two of 75 minutes tested |
| Private, removed or silent videos | A clear message, and no invented summary |
| Videos processed before | Back in 1 to 15 milliseconds |
| Tests on at least six videos | [16 videos](docs/TEST_RESULTS.md), with time, cost and limits |
| Architecture document | [3 pages](docs/ARCHITECTURE.md): the plan for 500 videos a day |
| How YouSumm works | [Section 3](docs/ARCHITECTURE.md#3-how-yousumm-works) of that document |
| Paid providers | [Prices, limits and reasons](docs/PROVIDERS.md) |
| Actual time spent | 3 working days |

## Limits

- **Downloading audio from YouTube is for this demo only.** YouTube's terms forbid it. The architecture document has the way for production.
- **We had no keys,** so the paid services have not given a real result yet.
- **The free models are small.** Arabic dialect is translated poorly, and some [mistakes](docs/TEST_RESULTS.md#quality-of-the-summaries) pass our checks.
- **YouTube sometimes refuses a computer for a while.** Zubda then listens, which takes a quarter to half of the video's length on an old laptop.
- **Not tested on a Mac.** We had none.
- **Assumed:** one user at a time, and results may be kept for 30 days.

## The code

The pipeline is in `backend/zubda` (Python), the page in `frontend/src` (React), and the measurements are in `tools`.

```bash
pip install -r requirements.txt pytest pytest-asyncio respx
cd backend && python -m pytest          # needs no key and no network
cd ../frontend && npm ci && npm test    # needs Node 22 or newer
npm run build                           # puts the page into backend/zubda/static
```

Built with [yt-dlp](https://github.com/yt-dlp/yt-dlp), [youtube-transcript-api](https://github.com/jdepoix/youtube-transcript-api), [Cohere Transcribe](https://cohere.com/blog/transcribe-2) (Apache-2.0), [OPUS-MT](https://github.com/Helsinki-NLP/OPUS-MT-train) (CC-BY-4.0), [faster-whisper](https://github.com/SYSTRAN/faster-whisper) and the [Readex Pro](https://github.com/ThomasJockin/readexpro) typeface (OFL).
