# Architecture

How the proof of concept becomes a service for 500 videos a day.

- **Cost:** $958 a month, or 6 cents a video
- **Time to launch:** eight weeks
- **Main open question:** what YouTube's terms allow

## 1. Components

![Architecture: the apps send a link to an API. Postgres holds the queue and the results. A worker gets the transcript, checks the text, translates, summarises and checks the quotes. A graphics card runs the speech model and the AI model.](images/architecture.svg)

| Step | Proof of concept | Production |
|---|---|---|
| Read the captions | Directly from YouTube | A paid service, because YouTube blocks servers |
| Transcribe videos without captions | Cohere Transcribe Nano | The full Cohere Transcribe, on a graphics card |
| Translate and summarise | OPUS-MT and the speaker's own sentences, or Qwen3 4B | Qwen3 14B, on the same card |
| Queue and storage | SQLite | Postgres |

- **Capacity.** One card with 24 GB runs both models. A day's videos take it about five hours at 300 tokens a second. [A smaller model](https://www.truefoundry.com/blog/vllm-benchmark) reached 348 to 851 on such a card.
- **Cache.** A repeated video comes from Postgres. A second language reuses the transcript.
- **Retries.** A failed call is tried once more, then the next route takes over. A run that stops continues from the last finished part.
- **Monitoring.** Alerts on the failures, time and cost of every route. 20 known videos run every day, half of them Arabic.
- **If the card fails,** a paid AI model takes over, then the offline method.

## 2. Fallback chain

| Route | Speed | Reliability | Per video | Rationale |
|---|---|---|---|---|
| 1. Saved result | 5 ms, measured | Under our control | Free | About 8% are repeats on YouSumm |
| 2. Supadata: captions | 2–5 s, expected | No uptime promise | $0.002 | Works when YouTube blocks our servers |
| 3. ScrapeCreators: captions | 3 s, its own figure | 98.2%, its own figure | $0.002 | A second, separate network |
| 4. Cohere Transcribe on the card | 1 min, expected | Under our control | Included in the card | The most accurate open model for Arabic with a commercial licence. Only for audio we may use |
| 5. Gemini: reads the link | 1 min, expected | A preview | $0.05 | Public videos, without a download |
| 6. Stop with the reason | At once | Always works | Free | No summary without a transcript |

The first route that returns good text wins. Text that is too thin, repeats itself or is in the wrong language is rejected. A service that refuses a request rests for 15 minutes, then longer each time.

## 3. How YouSumm works

Evidence: its store pages and 478 of its 113,307 public summary pages ([yousumm_pages.json](evidence/yousumm_pages.json)). The phone app was not run.

| | Finding | Evidence |
|---|---|---|
| Verified | It reads YouTube's captions | 387 of the 424 pages that name a method |
| Verified | Captions by people come before automatic ones | 36 of 36 videos that have both |
| Verified | For Arabic it relies on automatic captions | 20 of 23 Arabic videos. None used speech recognition |
| Verified | Two AI steps: key points, then tidying the text | Step times. Half of the videos finish within 45 seconds |
| Stated | It does not work without captions | The developer's reply in the App Store, August 2025 |
| Assumed | It uses an unofficial caption reader | Same field names as `youtube-transcript-api` |
| Assumed | It saves transcripts | 8% of the pages needed no time to find the captions |
| Assumed | It tried speech recognition and dropped it | Only two pages name Deepgram, from March 2025 |

Its chain ends when there are no captions. Zubda continues with speech recognition.

## 4. Videos without captions

- **Arabic accuracy.** In a [public test](https://huggingface.co/spaces/elmresearchcenter/open_universal_arabic_asr_leaderboard) the full Cohere model gets 20.0% of the words wrong, the small one 22.3% and Whisper 36.9%. Before launch the full model is tested on two hours of Gulf, Egyptian, Levantine and Maghrebi speech.
- **Silence.** Speech models invent words over music, so a voice detector runs first.
- **Getting the audio.** YouTube's [terms](https://www.youtube.com/t/terms) forbid downloading. The proof of concept does it for demonstration only. In production, creators connect their channel or upload the file, and Gemini reads other public videos by their link.

## 5. Paid services

The proof of concept needs none. Four are recommended for 500 videos a day. List prices, end of December 2026.

| Recommended | For | Price | Benefit | Limitations |
|---|---|---|---|---|
| [Supadata](https://supadata.ai/pricing) | Captions | $47 a month for 30,000 | Works when YouTube blocks our servers | 50 requests a second. No uptime promise |
| [ScrapeCreators](https://scrapecreators.com/) | Captions, as a backup | $47 once for 25,000 | A second network without a monthly fee | No uptime promise |
| [Gemini 3.5 Flash-Lite](https://aistudio.google.com/docs/pricing) | Videos without captions | About $0.05 a video | Reads the link, so nothing is downloaded | [A preview](https://aistudio.google.com/docs/video-understanding). Public videos only |
| [Cohere Transcribe 2.0](https://openrouter.ai/cohere/transcribe-2) | Speech, if the card fails | $0.09 an hour, on OpenRouter | The same model as on the card | 25 MB a file |

Supadata, Gemini and Cohere's own service are connected in the code, but not tested with real keys. ScrapeCreators and OpenRouter still have to be connected.

| Alternative | Price | Assessment |
|---|---|---|
| Captions: [youtube-transcript-api](https://github.com/jdepoix/youtube-transcript-api), [yt-dlp](https://github.com/yt-dlp/yt-dlp) | Free | YouTube blocks servers |
| Captions: [YouTube's official API](https://developers.google.com/youtube/v3/docs/captions/download) | Free | Only for people who may edit the video |
| Captions: [TranscriptAPI.com](https://transcriptapi.com/pricing), [SearchAPI](https://www.searchapi.io/pricing), [SerpApi](https://serpapi.com/pricing) | $2.50 to $10 for 1,000 | More expensive. SearchAPI promises 99.9% uptime |
| Speech: Groq, Whisper large-v3 turbo | $0.04 an hour | Fast, but 40.1% wrong in the Arabic test above |
| Speech: [ElevenLabs](https://elevenlabs.io/pricing/api), [Gemini 3.5 Transcribe](https://aistudio.google.com/docs/pricing) | $0.20 and $0.30 an hour | Strong in dialect: 16.1% wrong in [another test](https://arxiv.org/pdf/2611.19512) |
| Speech: [Deepgram](https://deepgram.com/pricing), AssemblyAI, Google, Azure, OpenAI | $0.15 to $0.96 an hour | No comparable figure for Arabic |

## 6. Monthly cost

| Item | Based on | A month |
|---|---|---|
| Graphics card | [AWS g6.xlarge](https://instances.vantage.sh/aws/ec2/g6.xlarge), $0.80 an hour, always on | $588 |
| App, queue, database, alerts | List prices of Render and Sentry | $250 |
| Captions | Supadata's plan for 30,000 videos | $47 |
| Videos without captions | One in ten, about $0.05 each with Gemini | $73 |
| **Total** | **15,000 videos of 36 minutes on average, 6 cents each** | **$958** |

[`tools/monthly_cost.py`](../tools/monthly_cost.py) holds every price and assumption. The models are free, so the total depends on where they run:

| AI model | Total a month | Notes |
|---|---|---|
| **Card rented by the hour** | **$958** | Can be stopped any day. Recommended for the start |
| Card with a one-year contract | $753 | Paid for the whole year |
| Own server, about $6,000 once | $370 and electricity | Pays for itself in 10 to 16 months. Needs maintenance |
| Hosted: gpt-oss-120b on Groq, or Gemini 3.5 Flash-Lite | $558 or $800 | Grows with every video |

The card is recommended although a hosted model can cost less at this volume. The texts stay in the system, nobody else can change the model or its price, and twice as many videos add about $75 a month instead of $260 to $500.

## 7. Risks

| Risk | Response |
|---|---|
| **YouTube blocks requests** | Two caption services, a pause after every refusal, test videos every day |
| **YouTube's terms** | Legal advice before launch, because bought captions give no rights to the text. Creators' videos come first |
| **Arabic quality** | A test for each dialect. The original stands beside every translation. Qwen3 14B is not tested yet, and a hosted model replaces it if it fails |
| **AI hallucinations** | A key point without its quote in the transcript is dropped. The opening paragraph gets its own check before launch |
| **App Store** | [Apple's rules](https://developer.apple.com/app-store/review/guidelines/): permission for other services' content (5.2.2), no download button (5.2.3), consent before text goes to an outside AI (5.1.2(i)), credits sold through Apple (3.1.1) |

## 8. Next steps and timeline

| Weeks | Work | Done when |
|---|---|---|
| 1 | Legal advice, accounts with the services, order the Arabic test | It is clear which sources may be used |
| 2–3 | Postgres, queue, graphics card, sign-in, uploads | 500 videos run in a day, and 95% end with text or the right reason |
| 4 | Arabic test of both models | The models are chosen by measured results |
| 5 | Monitoring, a load test, every service switched off once | Nothing stops when one service is down |
| 6–8 | iPhone app, accounts for creators, a test with 50 people | Apple approves the app |

This needs one full-time engineer and a part-time Arabic linguist.
