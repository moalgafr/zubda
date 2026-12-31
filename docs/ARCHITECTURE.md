# From proof of concept to 500 videos a day

**In short.** Volume is not the hard part: 500 videos a day is one every three minutes, and a single worker keeps up. The hard parts are getting the words without being blocked by YouTube, and getting Arabic right. We recommend buying caption access (Supadata, with ScrapeCreators behind it), using Cohere Transcribe for speech, and never downloading YouTube audio from our own servers. Expect about $1,600 a month, three quarters of it for the language model. The decision to make first is legal, not technical: which ways of getting text from YouTube the company is willing to stand behind.

## 1. How YouSumm works

YouSumm is a mobile app without a web version. Its site publishes finished summaries, and each page carries the data that produced it. We read 478 of the 113,307 pages in its sitemap, spread evenly over 22 months ([numbers](evidence/yousumm_pages.json)), plus the store listings and the developer's public replies. *Verified* means we saw it in that data ourselves, *stated* that the developer says so and we could not test it, and *assumed* that it is our reading.

| | Finding | Basis |
|---|---|---|
| Verified | It reads YouTube's captions. 387 of 424 pages that name a method say `youtube`. It lists the tracks (2.4 s), then fetches one (2.9 s). | Page data |
| Verified | Where a video has both, human captions come before automatic ones (36 of 36). | Page data |
| Verified | 20 of 23 Arabic videos used automatic captions, and none used speech recognition. | Page data |
| Verified | Two AI steps follow: key insights (13.7 s) and reformatting the text (19.1 s). All steps take 45 s at the median, 127 s at the 90th percentile. | Page data |
| Stated | Without captions it does not work (App Store reply, August 2025). | Store page |
| Assumed | Transcripts are reused: 8% of pages say `supabase`, take 0 s to list tracks and still run the AI steps. | Page data |
| Assumed | The caption route is unofficial, because the fields match the open-source `youtube-transcript-api` and the official API can't do this. | Field names |
| Assumed | Speech recognition was tried and dropped: two pages from March 2025 say `deepgram`, none later. | Page data |
| Assumed | Long videos are split and processed in parallel: a 1–2 hour video has 60% more insights than a 30–60 minute one in the same time. | Timings |

This is a view from outside. We did not run the app, which exists only for phones, and only finished summaries are public, so how often it fails is unknown. Store reviews mention links that return nothing and trouble with hour-long videos.

## 2. Fallback chain

A route is used only if it can add something. Three rules decide that, and all three run in the proof of concept:

1. **Skip what must fail.** If YouTube refuses one caption route, the other one that asks YouTube is skipped too. A refused service rests for 15 minutes, then twice as long each time.
2. **Check before trusting.** Text that is too thin, looping or in the wrong language is rejected and the next route runs.
3. **Stop when there is nothing to find.** Private, removed or speechless videos end with a reason. Nothing is ever summarised without a transcript.

| Order in production | Speed | Reliability | Cost per video | Why here |
|---|---|---|---|---|
| 1. Our own store | 5 ms, measured | Ours to keep up | none | 8% of requests, going by YouSumm's reuse |
| 2. Supadata | 2–5 s, expected | No promise published | $0.002 | Human and automatic captions, and the blocking is their problem |
| 3. ScrapeCreators | 3 s, vendor figure | 98.2% success, vendor figure | $0.002 | A second network, so one outage does not stop us |
| 4. Gemini, by link | about 1 min, expected | A preview that may change | about $0.05 | Captionless public videos, with no download on our side |
| 5. Cohere on audio we may use | about 1 min, expected | Production service | about $0.05 | The most accurate Arabic for the price. Section 3 says where the audio comes from |
| 6. An honest "no" | at once | Always works | none | Better than an invented summary |

The proof of concept puts the free routes first, since it runs on one home connection: `youtube-transcript-api`, `yt-dlp`, Supadata, hosted speech recognition, then a speech model on the machine itself, which needs no key and cannot run out. During testing YouTube refused our caption requests several times (HTTP 429), and each time the chain moved on to the speech model by itself. From a data centre those free routes are mostly blocked from the start.

## 3. Videos without captions

**Accuracy.** We compared both free Arabic options with captions written by people, on two talks, one Saudi and one Jordanian, 24 minutes in total. YouTube's automatic captions differed in 25.1% of words, and our local model (Cohere Transcribe Nano) in 24.8%. So the usual advice to replace automatic Arabic captions is not worth it with a small model: it took minutes and gained nothing. It should pay off with a stronger one. On the public Arabic leaderboard Cohere's full model gets 20.0% of words wrong, Nano 22.3% and Whisper large-v3 36.9%, which is why Whisper comes last for Arabic. Before launch we need our own test set: two hours of Gulf, Egyptian, Levantine and Maghrebi speech, transcribed by people, scored per dialect. English is easier: on a 75-minute lecture the local model differed in 11.8% of words, not counting "um" and "uh", and 95% of its lines began within two seconds of the human captions.

**Silence.** Speech models invent text over music and noise. A voice detector runs first, so a video of rain ends in "no speech" after ten seconds without reaching the model.

**Getting the audio.** YouTube's [terms](https://www.youtube.com/t/terms) forbid downloading without permission. The proof of concept does it with `yt-dlp`, for demonstration only. In production we would, in this order: let creators connect their channel, where the official API allows reading captions; accept uploads of a file the user has the rights to; sign licences with publishers; and pass public links to Gemini, which reads the video inside Google. That last one still leaves the rights question with us.

## 4. Providers

[PROVIDERS.md](PROVIDERS.md) compares 15 services by price, limits and accuracy. The choice in one table:

| Job | First choice | Second | Free or self-hosted option |
|---|---|---|---|
| Captions | Supadata, $47 for 30,000 a month | ScrapeCreators, $47 for 25,000, no expiry | `youtube-transcript-api`, `yt-dlp`: free, blocked in data centres |
| Speech | Cohere Transcribe 2.0 through OpenRouter, $0.09 an hour | ElevenLabs Scribe v2, $0.20, for hard dialect | Cohere's open model on our own GPU, about $540 a month, which pays off above 6,000 hours of audio |
| Language | Claude Opus 5.6 | Any OpenAI-compatible model | An open model such as Qwen3 4B, too slow without a graphics card and clumsy in Arabic, or OPUS-MT with extracted sentences, much weaker on dialect |

None of the caption services publishes an Arabic error rate or, except SearchAPI, an uptime promise. That is the reason for two of them and for our own monitoring.

## 5. Architecture

![Architecture: the apps talk to an API, which stores jobs and results in Postgres. A worker takes each job through the fallback chain, a quality check, translation and summary, and an evidence check.](architecture.svg)

- **Queue.** Postgres is enough at this volume (`FOR UPDATE SKIP LOCKED`), and one database is one thing less to run. A job is identified by video, language and pipeline version, so asking twice does the work once. Even at three minutes a video, one worker with 8 at a time clears 500 in just over three hours.
- **Retries.** Every call has a time limit. Temporary failures are tried twice, then the next route takes over. After three failed runs a person looks at the job. Finished parts of a long video are saved, so a run that was cut short goes on from there.
- **Caching.** Transcripts and summaries are stored separately, so a second language reuses the transcript. Private, removed and missing videos are remembered for 10 to 60 minutes.
- **Monitoring.** Alerts on the success rate per route, the share of videos ending without text, the cost per video, the share of points dropped by the evidence check, and a daily run of 20 known videos, half of them Arabic.

The proof of concept runs the same parts in one process, with SQLite for Postgres and a queue in memory.

## 6. Monthly cost

For 15,000 requests a month, 8% of them repeats. Average length 36 minutes (YouSumm's), half the videos in Arabic, two thirds translated, 10% without captions. [`tools/monthly_cost.py`](../tools/monthly_cost.py) holds every assumption and prints this table.

| Language model | Transcripts | Speech | Summaries | Translation | Servers | Month | Per video |
|---|---|---|---|---|---|---|---|
| Opus 5.6 for both (the code's default) | $47 | $75 | $1,127 | $2,735 | $250 | **$4,234** | $0.282 |
| Sonnet 5.6 for both | $47 | $75 | $564 | $1,368 | $250 | **$2,303** | $0.154 |
| Opus 5.6 to summarise, Haiku 5.5 to translate | $47 | $75 | $1,127 | $68 | $250 | **$1,567** | $0.104 |
| Gemini 3.5 Flash-Lite for both | $47 | $75 | $109 | $320 | $250 | **$801** | $0.053 |

We recommend the third row, if Arabic readers can't tell the translations apart in a blind test. Translating only what a user opens would cut that column further. Speech is cheap: every further 10% of videos without captions adds $75.

## 7. Risks

| Risk | What it means | What we do |
|---|---|---|
| YouTube blocks us | Free routes stop without warning. | Two paid services, rests after refusals, daily test videos. |
| YouTube's terms | Automated access and downloads are barred, and buying the text from a vendor does not make it ours. | Legal advice before launch. Creator-connected and uploaded content first. Link to the video and play it in YouTube's own player. |
| Arabic errors | With the free options, a quarter of the words differ from what a person wrote. | Own test set per dialect, stronger model, original text always shown beside the translation. A line the translator is lost in stays untranslated. |
| Invented content | [Published tests](https://github.com/vectara/hallucination-leaderboard) find unsupported claims in 2–12% of model summaries. | Every key point must quote the transcript. Code looks the quote up, takes the time from it, and drops points with a missing quote, a number nobody said, or the wrong language. The opening paragraph is checked only for numbers and language, so in production a second model compares it with the transcript, sentence by sentence. |
| App Store | [Guidelines](https://developer.apple.com/app-store/review/guidelines/) 5.2.2 and 5.2.3 on third-party content and downloads, 5.1.2(i) on sharing data with AI services, 3.1.1 on payments. | No download feature, named AI providers with consent, in-app purchase for credits. YouSumm's approval shows it is possible. |
| Personal data | YouSumm's public pages expose an internal user id. | Results are private by default, and no user id appears in shared pages. |

## 8. Next steps

| Weeks | Work | Done when |
|---|---|---|
| 1 | Legal view on sources. Accounts with the providers. Arabic test set ordered. | The allowed sources are written down |
| 2–3 | Postgres, queue, worker, sign-in, second caption service, uploads. | 500 a day, 95% with text or a correct reason |
| 4 | Arabic comparison of speech and translation models. | A model per dialect, from our own numbers |
| 5 | Monitoring, cost limits, load and failure tests. | No outage with any one provider off |
| 6–8 | iOS app, creator accounts, private beta with 50 people. | App Store approval |

One full-stack engineer and part-time help from an Arabic linguist can do this in about eight weeks.
