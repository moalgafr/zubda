# Zubda at 500 videos a day

**In short.** We keep our own method and run it on a bigger machine. We read the captions. If there are none, our own speech model listens. Our own AI model translates and summarises. 500 videos a day is one every three minutes, and one graphics card is enough. It costs about $960 a month, 6 cents a video. The hardest question is legal, not technical: what YouTube's terms allow.

## 1. The plan

![Architecture: the apps send a link to an API. Postgres holds the queue and the results. A worker gets the words, checks the text, translates, summarises and checks the quotes. Our own graphics card runs the speech model and the AI model.](architecture.svg)

The steps stay the same. Only the machines behind them grow.

| Step | Today, on a laptop | At 500 videos a day |
|---|---|---|
| Read the captions | Free, directly from YouTube | A paid service, because YouTube blocks servers |
| No captions: listen | Cohere Transcribe Nano | The full Cohere Transcribe, on our graphics card |
| Translate | OPUS-MT, or Qwen3 4B | Qwen3 14B, on the same card |
| Summarise | The speaker's own sentences, or Qwen3 4B | Qwen3 14B, on the same card |
| Check | Every key point must quote the transcript | The same |
| Save | SQLite | Postgres |

- **One card is enough.** Both models are free to use (Apache-2.0) and fit on a card with 24 GB. A day's work takes about five hours at 300 tokens a second. [A published test](https://www.truefoundry.com/blog/vllm-benchmark) reached 348 to 851 with a smaller model on another 24 GB card.
- **Queue and cache.** Postgres holds both. A repeated video comes from the store, and a second language reuses the transcript.
- **Retries.** A failed call is tried once more, then the next route takes over. After three failed runs a person looks at it. Long videos are saved part by part, so a run goes on where it stopped.
- **Monitoring.** Alerts when a route fails more often, gets slower or costs more. 20 known videos run every day, half of them Arabic.
- **If the card fails,** a paid AI model takes over, then the offline method. The code already works in this order.

## 2. Fallback chain

| Route | Speed | Reliability | Cost per video | Why here |
|---|---|---|---|---|
| 1. Saved result | 5 ms, measured | In our hands | Free | About 8% of requests are repeats, going by YouSumm |
| 2. Supadata: captions | 2–5 s, expected | No promise published | $0.002 | Fast, and being blocked is their problem |
| 3. ScrapeCreators: captions | 3 s, their figure | 98.2%, their figure | $0.002 | A second network |
| 4. Our speech model, on audio we may use | 1 min, expected | In our hands | In the card | The most accurate open model for Arabic that businesses may use |
| 5. Gemini: reads the link | 1 min, expected | A preview | $0.05 | Public videos, and we download nothing |
| 6. A clear "no" | At once | Always works | Free | Better than an invented summary |

The first route that returns good text wins. Three rules, all in the code today:

1. A service that refuses us rests for 15 minutes, then longer each time.
2. Text that is too thin, repeats itself or is in the wrong language is rejected.
3. Private, removed and silent videos stop with a reason. Nothing is summarised without a transcript.

In our tests YouTube refused us several times. Each time Zubda switched to listening by itself.

## 3. How YouSumm works

YouSumm is a phone app, and we did not run it. We read 478 of its 113,307 public summary pages, which carry technical data ([numbers](evidence/yousumm_pages.json)), and its store pages. *Verified* means we saw it in that data, *stated* that the developer says so, *assumed* that it is our own reading.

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

Its chain ends when there are no captions. Ours goes on and listens.

## 4. Videos without captions

**Arabic.** On two talks, one Saudi and one Jordanian, we compared both free ways with captions written by people. 25.1% of the words differed with YouTube's automatic captions, 24.8% with our small model. The full model should do better: on a [public Arabic test](https://huggingface.co/spaces/elmresearchcenter/open_universal_arabic_asr_leaderboard) it gets 20.0% of the words wrong, the small one 22.3% and Whisper 36.9%. Before launch we test it on two hours of Gulf, Egyptian, Levantine and Maghrebi speech.

**Silence.** Speech models invent words over music and noise. A voice detector runs first, so a video of rain ends with "no speech".

**Getting the audio.** YouTube's [terms](https://www.youtube.com/t/terms) forbid downloading. The proof of concept does it for the demonstration only. In production we use audio that creators give us, by connecting their channel or uploading the file, and audio that we license. For other public videos, Gemini reads the link inside Google.

## 5. Services we would pay for

| Service | For | Price | Reliability and limits |
|---|---|---|---|
| Supadata | Captions | $47 a month for 30,000 | 50 requests a second, far more than we need. No uptime promise |
| ScrapeCreators | Captions, if Supadata fails | $47 once for 25,000 | No uptime promise |
| Gemini 3.5 Flash-Lite | Public videos without captions | About $0.05 a video | A preview. Public videos only |
| Cohere, hosted | Listening, if our card fails | $0.09 an hour of audio | 25 MB a file, so long videos are cut |

The free ways don't grow with us: YouTube blocks servers, and its official API gives captions only to people who may edit the video. [PROVIDERS.md](PROVIDERS.md) compares 14 paid services.

## 6. Cost a month

For 15,000 requests: 36 minutes on average (YouSumm's figure), half of them Arabic, two thirds translated, 10% without captions. [`tools/monthly_cost.py`](../tools/monthly_cost.py) holds every assumption.

| Who translates and summarises | Captions | No captions | AI model | Servers | Month | Per video |
|---|---|---|---|---|---|---|
| **Our own card, rented by the hour** | $47 | $73 | $588 | $250 | **$958** | $0.064 |
| Our own card, one-year contract | $47 | $73 | $383 | $250 | $753 | $0.050 |
| Paid: Gemini 3.5 Flash-Lite | $47 | $73 | $429 | $250 | $800 | $0.053 |
| Paid: gpt-oss-120b on Groq | $47 | $73 | $187 | $250 | $558 | $0.037 |

The cheapest paid model costs less at this size. We still choose our own: we send the texts to nobody, nobody can change the model or its price, and twice as many videos cost about $75 more a month instead of $260 to $500. We start by the hour and sign for a year after the Arabic test. From about 1,000 videos a day that is also the cheapest.

## 7. Risks

| Risk | What we do |
|---|---|
| **YouTube blocks us** | Two caption services, a pause after every refusal, test videos every day. |
| **YouTube's terms** | Legal advice before launch: buying captions or sending a link does not give us rights to the text. Creators' own videos first. We link to every video and play it in YouTube's player. |
| **Arabic quality** | Our own test for each dialect. The original stands beside every translation. We have tried only the small AI model, so it is an assumption that the larger one is good enough. If the test says no, a paid model takes its place. |
| **Invented content** | Code looks for the quote behind every key point and drops the point if nobody said it. The opening paragraph is checked only for numbers and language. Before launch it gets a check of its own. |
| **App Store** | [Apple's rules](https://developer.apple.com/app-store/review/guidelines/): permission for other services' content (5.2.2), no download button (5.2.3), consent before text goes to an outside AI (5.1.2(i)), credits sold through Apple (3.1.1). |

## 8. Next steps

| Weeks | Work | Done when |
|---|---|---|
| 1 | Legal advice, accounts with the services, order the Arabic test | We know which sources we may use |
| 2–3 | Postgres, queue, graphics card with both models, sign-in, uploads | 500 videos run in a day, and 95% end with text or the right reason |
| 4 | Arabic test of the speech model and the AI model | We choose the models by our own numbers |
| 5 | Monitoring, a load test, every service switched off once | Nothing stops when one service is down |
| 6–8 | iPhone app, accounts for creators, a test with 50 people | Apple approves the app |

One engineer full time and an Arabic linguist part time need about eight weeks.
