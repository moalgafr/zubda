# Architecture

This document describes how the proof of concept becomes a service for about 500 videos a day, which is one every three minutes. The method stays the same: read the captions, transcribe the audio if there are none, translate, summarise, and check every key point against the transcript. One graphics card runs the speech model and the AI model. The estimated cost is $958 a month, or 6 cents a video. The main open question is a legal one: what YouTube's terms allow.

## 1. Components

![Architecture: the apps send a link to an API. Postgres holds the queue and the results. A worker gets the transcript, checks the text, translates, summarises and checks the quotes. A graphics card runs the speech model and the AI model.](images/architecture.svg)

| Step | Proof of concept | Production |
|---|---|---|
| Read the captions | Directly from YouTube, free | A paid service, because YouTube blocks servers |
| Transcribe videos without captions | Cohere Transcribe Nano | The full Cohere Transcribe, on the graphics card |
| Translate | OPUS-MT, or Qwen3 4B | Qwen3 14B, on the same card |
| Summarise | The speaker's own sentences, or Qwen3 4B | Qwen3 14B, on the same card |
| Check | Every key point must quote the transcript | The same |
| Save | SQLite | Postgres |

- **Capacity.** Both models are free to use (Apache-2.0) and fit on a card with 24 GB. A day's work takes about five hours at 300 tokens a second. [A published test](https://www.truefoundry.com/blog/vllm-benchmark) reached 348 to 851 with a smaller model on another 24 GB card. The test laptop needed 17 minutes for a 12-minute video, so the same work would take 17 of them.
- **Queue and cache.** Postgres holds both. A repeated video comes from the store, and a second language reuses the transcript.
- **Retries.** A failed call is tried once more, then the next route takes over. After three failed runs a person looks at it. Long videos are saved part by part, so a run continues where it stopped.
- **Monitoring.** Alerts when a route fails more often, gets slower or costs more. 20 known videos run every day, half of them Arabic.
- **Failure of the card.** A paid AI model takes over, then the offline method. The code already works in this order.

## 2. Fallback chain

| Route | Speed | Reliability | Per video | Rationale |
|---|---|---|---|---|
| 1. Saved result | 5 ms, measured | Under our control | Free | About 8% are repeats, based on YouSumm's pages |
| 2. Supadata: captions | 2–5 s, expected | No uptime promise | $0.002 | Fast, and not affected when YouTube blocks our servers |
| 3. ScrapeCreators: captions | 3 s, its own figure | 98.2%, its own figure | $0.002 | A second, separate network |
| 4. Cohere Transcribe on the card | 1 min, expected | Under our control | Included in the card | The most accurate open model for Arabic with a commercial licence. Only for audio we may use |
| 5. Gemini: reads the link | 1 min, expected | A preview | $0.05 | Public videos, without a download |
| 6. Stop with the reason | At once | Always works | Free | No summary without a transcript |

The first route that returns good text wins. Three rules apply, and all are in the code today:

1. A service that refuses a request rests for 15 minutes, then longer each time. YouTube refused several times during the tests, and the next route took over.
2. Text that is too thin, repeats itself or is in the wrong language is rejected.
3. Private, removed and silent videos stop with a reason.

## 3. How YouSumm works

The findings come from YouSumm's store pages and from 478 of its 113,307 public summary pages, which carry technical data ([numbers](evidence/yousumm_pages.json)). The phone app itself was not run. *Verified*: seen in that data. *Stated*: the developer says so. *Assumed*: our interpretation.

| | Finding | Evidence |
|---|---|---|
| Verified | It reads YouTube's captions | 387 of the 424 pages that name a method |
| Verified | Captions by people come before automatic ones | 36 of 36 videos that have both |
| Verified | For Arabic it relies on automatic captions | 20 of 23 Arabic videos. None used speech recognition |
| Verified | Two AI steps follow: key points, then tidying the text | Step times. Half of the videos finish within 45 seconds |
| Stated | Without captions it does not work | App Store reply, August 2025 |
| Assumed | It uses an unofficial caption reader | Same field names as `youtube-transcript-api` |
| Assumed | It saves transcripts | 8% of the pages needed no time to find the captions |
| Assumed | It tried speech recognition and dropped it | Two pages from March 2025 name Deepgram, none later |

YouSumm's chain ends when there are no captions. Zubda continues with speech recognition.

## 4. Videos without captions

**Arabic accuracy.** On a Saudi and a Jordanian talk, 25.1% of the words in YouTube's automatic captions differed from captions by people, and 24.8% with the small speech model of the proof of concept. The full model should do better: 20.0% wrong on a [public Arabic test](https://huggingface.co/spaces/elmresearchcenter/open_universal_arabic_asr_leaderboard), against 22.3% for the small one and 36.9% for Whisper. Before launch it is tested on two hours of Gulf, Egyptian, Levantine and Maghrebi speech.

**Silence.** Speech models invent words over music. A voice detector runs first, so a video of rain ends with "no speech".

**Getting the audio.** YouTube's [terms](https://www.youtube.com/t/terms) forbid downloading. The proof of concept does it for demonstration only. In production the audio comes from creators, who connect their channel or upload the file, or it is licensed. For other public videos, Gemini reads the link inside Google.

## 5. Paid services

| Service | For | Price | Reliability and limits |
|---|---|---|---|
| Supadata | Captions | $47 a month for 30,000 | 50 requests a second. No uptime promise |
| ScrapeCreators | Captions, if Supadata fails | $47 once for 25,000 | No uptime promise |
| Gemini 3.5 Flash-Lite | Public videos without captions | About $0.05 a video | A preview. Public videos only |
| Cohere, hosted | Speech recognition, if the card fails | $0.09 an hour of audio | 25 MB a file, so long videos are cut |

The free options don't scale: YouTube blocks servers, and its official API gives captions only to people who may edit the video. The [list of paid services](PROVIDERS.md) compares 14 of them.

## 6. Monthly cost

The models are free. The cost comes from the machines that run them all day, and from the captions.

| Item | Based on | A month |
|---|---|---|
| Graphics card | AWS g6.xlarge, $0.80 an hour, always on | $588 |
| App, queue, database, alerts | List prices of Render and Sentry | $250 |
| Captions | Supadata's plan for 30,000 videos | $47 |
| Videos without captions | One in ten, about $0.05 each with Gemini | $73 |
| **Total** | **15,000 videos, 6 cents each** | **$958** |

The total depends on how the AI model runs:

| AI model | Total a month | Notes |
|---|---|---|
| **Rented card, by the hour** | **$958** | Can be stopped any day. Recommended for the start |
| Rented card, one-year contract | $753 | Paid for the whole year |
| Own server, about $6,000 once, half of it for [the card](https://www.buildcores.com/products/GPU/jzwaa3yau/NVIDIA-RTX-PRO-4000-Blackwell-24GB-GDDR7) | $370 and electricity | Pays for itself in 10 to 16 months. Needs maintenance |
| Hosted: Gemini 3.5 Flash-Lite | $800 | Grows with every video |
| Hosted: gpt-oss-120b on Groq | $558 | Grows with every video |

At this volume, the cheapest hosted model costs less than a rented card. A self-hosted model is still the recommendation: the texts stay in the system, nobody else can change the model or its price, and twice as many videos add about $75 a month instead of $260 to $500. After the Arabic test, a one-year contract or an own server lowers the cost.

Averages: 36 minutes a video (from YouSumm's pages), half of them Arabic, two thirds translated. [`tools/monthly_cost.py`](../tools/monthly_cost.py) holds every price and assumption.

## 7. Risks

| Risk | Response |
|---|---|
| **YouTube blocks requests** | Two caption services, a pause after every refusal, test videos every day. |
| **YouTube's terms** | Legal advice before launch: buying captions or sending a link does not give rights to the text. Creators' own videos come first. Every result links to the video and plays it in YouTube's player. |
| **Arabic quality** | A separate test for each dialect. The original stands beside every translation. Only the small AI model has been tried, so it is an assumption that the larger one is good enough. If the test fails, a hosted model takes its place. |
| **AI hallucinations** | Code looks for the quote behind every key point and drops the point if there is none. The opening paragraph is checked only for numbers and language. Before launch it gets a check of its own. |
| **App Store** | [Apple's rules](https://developer.apple.com/app-store/review/guidelines/): permission for other services' content (5.2.2), no download button (5.2.3), consent before text goes to an outside AI (5.1.2(i)), credits sold through Apple (3.1.1). |

## 8. Next steps and timeline

| Weeks | Work | Done when |
|---|---|---|
| 1 | Legal advice, accounts with the services, order the Arabic test | It is clear which sources may be used |
| 2–3 | Postgres, queue, graphics card with both models, sign-in, uploads | 500 videos run in a day, and 95% end with text or the right reason |
| 4 | Arabic test of the speech model and the AI model | The models are chosen by measured results, and the card is rented or bought |
| 5 | Monitoring, a load test, every service switched off once | Nothing stops when one service is down |
| 6–8 | iPhone app, accounts for creators, a test with 50 people | Apple approves the app |

The plan takes about eight weeks with one full-time engineer and a part-time Arabic linguist.
