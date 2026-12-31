# Paid providers

The proof of concept needs none of these. It runs on free routes and local models, and each key you add makes it faster or better. This page says which services are worth paying for in production, what they cost and what they can't do.

Prices are list prices in US dollars, read on the vendors' own pages on 29 and 30 December 2026. "1,000 videos" always means 1,000 transcripts of videos that already have captions.

## Recommended

| Job | Provider and plan | Cost at 500 videos a day | Why this one |
|---|---|---|---|
| Read captions | **[Supadata](https://supadata.ai/pricing)**, Mega, $47 a month for 30,000 credits | $47 | YouTube blocks data-centre addresses, and here that is the vendor's problem. One credit per captioned video, 50 requests a second, clear error codes for private and removed videos. |
| Read captions when Supadata fails | **[ScrapeCreators](https://scrapecreators.com/)**, $47 once for 25,000 credits | about $2 of credits | A second network with no monthly fee and no expiry, which suits a backup. The site shows a live success rate of 98.2%. |
| Recognise speech | **[Cohere Transcribe 2.0](https://openrouter.ai/cohere/transcribe-2)** through OpenRouter, pay as you go | about $75 if 10% of videos lack captions | The most accurate Arabic among models we could also run ourselves (Apache-2.0), at $0.09 an hour. The proof of concept already runs its small sibling locally. |
| Recognise difficult dialect | **[ElevenLabs Scribe v2](https://elevenlabs.io/pricing/api)**, $0.20 an hour | only what is sent to it | Ahead of Cohere on dialect in a published test. Buy it only if our own Arabic test confirms that. |
| Summarise and translate | **[Claude](https://platform.claude.com/docs/en/about-claude/pricing)**, pay as you go | $1,200 to $3,900, depending on the model that translates | Can be held to a fixed answer format in which every point carries a quote, so code can check each one against the transcript. See [the cost table](ARCHITECTURE.md#6-monthly-cost). |

The adapters for Supadata, Cohere, Groq, Gemini and Claude are in the code. They were written from the vendors' documentation, and their tests replay the response formats described there. **No real key was available, so none of them has brought back a real result yet.** What we could check live: we sent each service one request with a made-up key. Every address answered, and Zubda understood every refusal. ScrapeCreators and ElevenLabs have no adapter yet.

**How to buy Cohere.** Our adapter calls Cohere's own endpoint, which gives out free keys for tests: [1,000 requests a month, 20 a minute](https://docs.cohere.com/docs/rate-limits), and no commercial use. For production Cohere asks you to talk to sales or rent a dedicated machine. The price per hour of audio applies through OpenRouter, which accepts the same kind of upload, so switching means changing the address, the key and the model name in `CohereASR`.

## Reading captions

| Service | Per 1,000 videos | Smallest plan | Limits and gaps |
|---|---|---|---|
| Supadata | $1.57 (Mega) to $5.67 (Pro) | Free: 100 a month | 1 request a second when free, 10 on Pro, 50 on Mega. Can also recognise speech at 2 credits a minute, which is far dearer than Cohere. |
| ScrapeCreators | $1.88, or $0.99 in packs of 500,000 | 100 free credits | No account limits stated. No uptime promise without an enterprise contract. |
| [TranscriptAPI.com](https://transcriptapi.com/pricing) | $5.00 for the first 1,000, then $2.50 | $5 a month | 5,000 requests a minute. No uptime promise. |
| [SearchAPI](https://www.searchapi.io/pricing) | about $6.67 | Monthly plans | 99.9% uptime promise. Worth its price only if a contract needs one. |
| [SerpApi](https://serpapi.com/pricing) | about $10 | Monthly plans | Mature, but the dearest of the group. |

None of them says how it treats Arabic. They return YouTube's own captions, so Arabic quality is YouTube's quality wherever a person hasn't written the captions.

### Free ways, and why they don't scale

| Route | What stops it |
|---|---|
| [youtube-transcript-api](https://github.com/jdepoix/youtube-transcript-api) and [yt-dlp](https://github.com/yt-dlp/yt-dlp) | YouTube blocks the address. During testing even a home connection was refused several times. Cloud addresses are mostly blocked from the start. Residential proxies work around that at about [$3.50 per GB](https://www.webshare.io/pricing), but they are a workaround for a block, not permission. |
| [Official YouTube Data API](https://developers.google.com/youtube/v3/docs/captions/download) | Downloading captions needs permission to edit that video. It is the right route for creators who connect their own channel, and useless for anyone else's video. |

## Recognising speech

| Service | Per audio hour | Free allowance | Notes for Arabic |
|---|---|---|---|
| Cohere Transcribe 2.0 | $0.09, or $0.03 for Nano, through OpenRouter | Test key from Cohere: 1,000 requests a month, 20 a minute | 25 MB per file, so long videos are cut into parts. Gives the start and end time of every word. |
| Groq Whisper large-v3 turbo | $0.04 | 2 hours of audio a day, 30 minutes in any hour | Very fast and cheap. Whisper is the weakest here on Arabic. |
| ElevenLabs Scribe v2 | $0.20 | 4.5 hours | Strong on dialect, word times, speaker labels. |
| [Gemini Transcribe 1](https://ai.google.dev/gemini-api/docs/pricing) | about $0.19 | Free tier for tests | Google's newest. The one before it, Gemini 3.5 Transcribe (about $0.30), is strong on dialect. Google's general Gemini models can also [read a YouTube link themselves](https://ai.google.dev/gemini-api/docs/video-understanding), so no audio is downloaded. That feature is a preview and covers public videos only. |
| [Deepgram Nova-3](https://deepgram.com/pricing) | $0.26 to $0.31 | $200 of credit | 17 Arabic variants. |
| AssemblyAI Universal-2 | $0.15 | $50 of credit | Arabic supported, no dialect figures published. |
| Google Chirp 3 | $0.96, or $0.18 in batches | $300 of trial credit for all of Google Cloud | 19 Arabic variants. Batch results can take hours. |
| [Azure Speech](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/regions) | $0.36 fast, $0.18 in batches | 5 hours a month, real time only | 18 Arabic variants. Can keep audio in the UAE or Qatar, though without the fast mode. |
| OpenAI gpt-transcribe | $0.27 | None | No timestamps, which rules it out here. |

**Running the model ourselves.** Cohere's weights are free to use (Apache-2.0). One [L4 graphics card on Modal](https://modal.com/pricing) costs $0.74 an hour, or about $540 a month if it never sleeps. That buys about 6,000 hours of audio at $0.09 an hour. At 500 videos a day we expect some 830 hours, so buying is cheaper until volume grows sevenfold.

### How accurate is each on Arabic?

Share of words wrong, lower is better. The two sources use different recordings, so compare within a column only.

| Model | [Open Universal Arabic ASR Leaderboard](https://huggingface.co/spaces/elmresearchcenter/open_universal_arabic_asr_leaderboard) (average of five sets) | [Commercial dialect test](https://arxiv.org/pdf/2611.19512): all, Egyptian, Saudi |
|---|---|---|
| Cohere Transcribe 2 | 20.0% | not tested |
| Cohere Transcribe 2 Nano (runs locally in the proof of concept) | 22.3% | not tested |
| Whisper large-v3 | 36.9% | 26.6%, 28.1%, 31.1% |
| Whisper large-v3 turbo | 40.1% | not tested |
| Sirocco (its licence forbids commercial use) | 19.3% | not tested |
| ElevenLabs Scribe v2 | not listed | 16.1%, 15.2%, 21.4% |
| Gemini 3.5 Transcribe | not listed | 16.1%, 14.3%, 20.7% |
| Microsoft MAI-Transcribe-2 | not listed | 13.5%, 13.3%, 16.9% |

The authors of the second test sell a competing model, so treat it as a hint. Neither source covers YouTube's own automatic captions, which is why we [measured those ourselves](TEST_RESULTS.md#accuracy-of-the-transcripts).

## Summarising and translating

Price per million tokens, and what an average 36-minute video costs at the token counts in [`tools/monthly_cost.py`](../tools/monthly_cost.py).

| Model | Input | Output | Summary | Translation |
|---|---|---|---|---|
| Claude Opus 5.6 | $4.00 | $20.00 | $0.082 | $0.297 |
| Claude Sonnet 5.6 | $2.00 | $10.00 | $0.041 | $0.149 |
| Claude Haiku 5.5 | $0.10 | $0.50 | $0.002 | $0.007 |
| Gemini 3.5 Flash-Lite | $0.30 | $2.50 | $0.008 | $0.035 |
| gpt-oss-120b on Groq | $0.33 | $0.71 | $0.005 | $0.013 |

Opus is the default for both jobs. Translation writes the whole transcript out again, so it costs three to four times as much as the summary. It is the first place to try a cheaper model, after a blind comparison by Arabic readers. Two settings, `ZUBDA_CLAUDE_SUMMARY_MODEL` and `ZUBDA_CLAUDE_TRANSLATE_MODEL`, change it.

Limits to know about: Claude Opus 5.6 requires 30-day data retention at Anthropic. Claude Haiku 5.5 costs five times as much for requests over 100,000 tokens, which only the summary of a video of five hours or more would reach. Text sent to Gemini's free tier may be used to improve Google's products, so use the free tier only for tests. Groq's [free tier](https://console.groq.com/docs/rate-limits) takes 8,000 tokens a minute and refuses larger requests, so Zubda sends it short parts and waits in between.

**Running the model ourselves.** Qwen3 4B, free and open (Apache-2.0), wrote the summaries in `demo.html` on our laptop. It needs no key and no text leaves the computer. But without a graphics card it writes fewer than three tokens a second, it translates into Arabic [worse than the offline translator](TEST_RESULTS.md#quality-of-the-translations), and its summaries contain [mistakes](TEST_RESULTS.md#quality-of-the-summaries). That is enough for a demonstration or for private use, not for 500 videos a day.
