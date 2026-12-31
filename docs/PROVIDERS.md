# Paid services

None is required for the proof of concept, which runs on free routes and local models. For 500 videos a day, four services are recommended.

Prices are list prices in US dollars, read on the providers' pages between 29 and 31 December 2026.

## Recommended

| Service | For | Price | At 500 a day | Benefit | Limitations |
|---|---|---|---|---|---|
| [Supadata](https://supadata.ai/pricing) | Captions | $47 a month for 30,000 videos | $47 | YouTube blocks servers. Supadata reads the captions from its own network | 50 requests a second. No uptime promise |
| [ScrapeCreators](https://scrapecreators.com/) | Captions, if Supadata fails | $47 once for 25,000 videos | About $2 | A second network without a monthly fee | 98.2% success, by its own figure. No uptime promise |
| [Gemini 3.5 Flash-Lite](https://aistudio.google.com/docs/pricing) | Public videos without captions | About $0.05 a video | About $73 | It reads the link inside Google, so nothing is downloaded | [A preview](https://aistudio.google.com/docs/video-understanding), so it may change |
| [Cohere Transcribe 2.0](https://openrouter.ai/cohere/transcribe-2), hosted | Speech recognition, if the graphics card fails | $0.09 an hour of audio | $0 | The same model as on the card | 25 MB a file |

Supadata, Gemini and Cohere are connected in the code, but have not been tested with real keys. Each one was called with an invalid key, and Zubda understood every refusal. ScrapeCreators still needs its connection. The code calls Cohere's own address, where free keys are for tests only. The price above is OpenRouter's, so the address and the key change.

## Captions

| Service | 1,000 videos | Notes |
|---|---|---|
| Supadata | $1.57 to $5.67 | 100 a month free. 1 to 50 requests a second, depending on the plan |
| ScrapeCreators | $0.99 to $1.88 | 100 free |
| [TranscriptAPI.com](https://transcriptapi.com/pricing) | $2.50 to $5.00 | 5,000 requests a minute. No uptime promise |
| [SearchAPI](https://www.searchapi.io/pricing) | About $6.67 | The only one with an uptime promise: 99.9% |
| [SerpApi](https://serpapi.com/pricing) | About $10 | The most expensive |
| Free: [youtube-transcript-api](https://github.com/jdepoix/youtube-transcript-api), [yt-dlp](https://github.com/yt-dlp/yt-dlp) | $0 | YouTube blocks servers, and at times even a home connection |
| Free: [YouTube's official API](https://developers.google.com/youtube/v3/docs/captions/download) | $0 | Only for people who may edit the video, so it suits creators who connect their channel |

They all return YouTube's own captions, so none is better in Arabic.

## Speech recognition

| Service | An hour of audio | Arabic words wrong | Notes |
|---|---|---|---|
| **Cohere Transcribe 2.0** | $0.09, or self-hosted | 20.0% (A) | Gives the time of every word |
| Cohere Transcribe Nano | $0.03, or free on a laptop | 22.3% (A) | Used in the proof of concept |
| Groq, Whisper large-v3 turbo | $0.04 | 40.1% (A) | Fast and cheap, but weak in Arabic |
| ElevenLabs Scribe v2 | [$0.20](https://elevenlabs.io/pricing/api) | 16.1% (B) | Strong in dialect |
| Gemini 3.5 Transcribe | [About $0.30](https://aistudio.google.com/docs/pricing) | 16.1% (B) | Strong in dialect |
| Deepgram Nova-3 | [$0.26 to $0.31](https://deepgram.com/pricing) | No figure | 17 kinds of Arabic |
| AssemblyAI Universal-2 | $0.15 | No figure | No figures for dialects |
| Google Chirp 3 | $0.96, or $0.18 in batches | No figure | A batch can take hours |
| Azure Speech | $0.36, or $0.18 in batches | No figure | Can keep the audio [in the UAE or Qatar](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/regions) |
| OpenAI gpt-transcribe | $0.27 | No figure | Gives no timestamps, so it is not suitable |

A: a [public test](https://huggingface.co/spaces/elmresearchcenter/open_universal_arabic_asr_leaderboard), average of five sets. B: a [test of dialects](https://arxiv.org/pdf/2611.19512) by the makers of a competing model. The recordings differ, so only A with A and B with B can be compared.

**Cohere is the recommendation.** It is the most accurate open model for Arabic with a commercial licence, and it can run on the graphics card. ElevenLabs is the alternative if a dialect causes trouble.

## AI models

A self-hosted model is the recommendation, with a hosted one as the backup.

| Model | Price | An average video |
|---|---|---|
| **[Qwen3 14B](https://huggingface.co/Qwen/Qwen3-14B-AWQ), self-hosted** | $588 a month, or $383 with a one-year contract | The same price until the card is full |
| Gemini 3.5 Flash-Lite | $0.30 in, $2.50 out for a million tokens | $0.031 |
| gpt-oss-120b on Groq | $0.33 in, $0.71 out for a million tokens | $0.014 |

The card is an Nvidia L4 with 24 GB, in a rented machine ([AWS g6.xlarge](https://instances.vantage.sh/aws/ec2/g6.xlarge), $0.80 an hour). [Section 6 of the architecture document](ARCHITECTURE.md#6-monthly-cost) compares the options. Google may use texts from Gemini's free tier to improve its products, so that tier is for tests only.
