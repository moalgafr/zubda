# Test results

**In short.** We ran 16 videos: eleven with speech, five that can't be summarised. All eleven came back with a transcript, a translation and a summary, whether they had captions or not, including two of 75 minutes. The other five ended with the right reason and no summary. With captions, an 18-minute talk takes about half a minute. Without them, listening takes between a quarter and half of the video's length on an old laptop. Asking again takes a few milliseconds. Everything here ran without an API key and cost nothing. The weakest part is the offline translation of Arabic dialect.

## How we tested

On a 2017 laptop (Intel Core i5-7300U with two cores, 8 GB of memory, no graphics card) with a home internet connection, on 30 December 2026. Each video ran once without the cache and was then asked for again. [`tools/matrix.py`](../tools/matrix.py) repeats the runs, and [evidence/runs.json](evidence/runs.json) holds the raw numbers, including every route that was tried.

## Videos with speech

| Video | Length | Output | Text from | Transcript | Translation | Summary | Total | Again | Hosted price |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| [English talk, captions by people](https://www.youtube.com/watch?v=arj7oStGLkU) | 14.1 min | Arabic | human captions | 2.1 s | 0.2 s | 5.4 s | 8.9 s | 5 ms | $0.06 |
| [English talk, captions by people](https://www.youtube.com/watch?v=arj7oStGLkU); YouTube refused us | 14.1 min | Arabic | speech recognition | 3 min 50 s | 36.7 s | 6.5 s | 4 min 34 s | 3 ms | $0.21 |
| [Arabic talk, captions by people](https://www.youtube.com/watch?v=lgyPlO5ydSU) | 9.0 min | English | human captions | 1.6 s | 21.2 s | 4.3 s | 27.9 s | 2 ms | $0.12 |
| [Arabic talk, automatic captions only](https://www.youtube.com/watch?v=foBHMKhSHu4) | 18.0 min | English | automatic captions | 1.7 s | 30.3 s | 1.9 s | 34.6 s | 3 ms | $0.17 |
| [Arabic news report, no captions](https://www.youtube.com/watch?v=r_Yrf3KmgdU) | 3.3 min | English | speech recognition | 88.0 s | 5.7 s | 8.3 s | 1 min 43 s | 1 ms | $0.06 |
| [Arabic talk in Egyptian dialect, no captions](https://www.youtube.com/watch?v=Dgj9fQYbCZY) | 12.6 min | English | speech recognition | 5 min 6 s | 42.9 s | 9.2 s | 5 min 58 s | 3 ms | $0.18 |
| [Arabic talk, no captions, answered in Arabic](https://www.youtube.com/watch?v=now2Yu5WduU) | 7.5 min | Arabic | speech recognition | 2 min 55 s | not needed | under 0.1 s | 2 min 56 s | 1 ms | $0.06 |
| [English talk, no captions](https://www.youtube.com/watch?v=dh0pJdgY6Lc) | 3.3 min | Arabic | speech recognition | 95.4 s | 9.6 s | 6.4 s | 1 min 52 s | 1 ms | $0.08 |
| [Arabic lecture in demo.html, automatic captions only](https://www.youtube.com/watch?v=HLDiiaXmg5o); YouTube refused us | 3.4 min | English | speech recognition | 71.8 s | 6.5 s | 6.5 s | 86.1 s | 1 ms | $0.07 |
| [English lecture in demo.html, captions by people](https://www.youtube.com/watch?v=6W0MHZ4jb4A); YouTube refused us | 11.8 min | Arabic | speech recognition | 3 min 46 s | 27.9 s | 7.6 s | 4 min 23 s | 2 ms | $0.20 |
| [English lecture over an hour, captions by people](https://www.youtube.com/watch?v=jGwO_UgTS7I) | 75.3 min | Arabic | human captions | 2.0 s | 3 min 29 s | 6.7 s | 3 min 39 s | 15 ms | $0.89 |
| [Arabic podcast over an hour, captions by people](https://www.youtube.com/watch?v=6GI89f8TuCc) | 74.9 min | Arabic | human captions | 1.9 s | not needed | 0.1 s | 3.1 s | 5 ms | $0.13 |
| [The same lecture, caption routes switched off](https://www.youtube.com/watch?v=jGwO_UgTS7I) | 75.3 min | English | speech recognition | 19 min 55 s | not needed | 0.5 s | 19 min 57 s | not measured | $0.23 |

*Again* is the time to get the same result a second time. *Hosted price* is what the run would cost at list prices with Cohere for speech and Claude Opus 5.6 for language. We spent $0.

The English talk appears twice because YouTube refused our caption requests the second time. Zubda then listened to the audio without being told to. The two demo lectures have captions as well, but YouTube was refusing us again when we measured them. The last row is the slowest run: speech recognition on a lecture of 75 minutes, while other programs were busy on the same laptop.

After the first runs we improved how key points are chosen without a key. That step takes less than a second and returns as many points as before, so the times still hold. The judgement of the summaries further down is about the final version.

## Videos that can't be summarised

| Video | Ends with | After |
| --- | --- | --- |
| [Rain, no speech](https://www.youtube.com/watch?v=vw8WxcIoixY) | `NO_SPEECH` | 10.4 s |
| [Private](https://www.youtube.com/watch?v=yZIXLfi8CZQ) | `VIDEO_PRIVATE` | 0.7 s |
| [Removed](https://www.youtube.com/watch?v=6SJNVb0GnPI) | `VIDEO_REMOVED` | 0.5 s |
| [Age-restricted](https://www.youtube.com/watch?v=HtVdAasjOgU) | `AGE_RESTRICTED` | 0.7 s |
| [Does not exist](https://www.youtube.com/watch?v=Q39EVAstoRM) | `VIDEO_NOT_FOUND` | 0.4 s |

Each of them shows the reader what happened and what to try instead. None of them produced a summary.

## Fallbacks

The brief asks for at least two. There are seven routes to the text, so six fallbacks, and they switch by themselves:

| What goes wrong | What happens | Seen |
|---|---|---|
| YouTube refuses to give captions (HTTP 429) | The other route to the same service is skipped, the audio is transcribed, and YouTube is left alone for 15 minutes, then twice as long each time | Live, several times |
| The video has no captions | The caption routes are skipped at once and the audio is transcribed | Live, in five videos |
| YouTube refuses the audio link (HTTP 403) | A new link is requested, up to three times | Live once, and in tests |
| A route hangs, crashes or returns rubbish | The next route takes over | In tests |
| A key is wrong or a quota is used up | Only that provider is paused | In tests |
| The language model fails, breaks its format or answers in the wrong language | It is asked again, then the next model, then the offline method | In tests, and live with a small local model |
| Every route fails | The run ends with the reason for each route, and no summary | Live, with routes switched off |

To see it yourself, switch routes off in the browser, or use `--without captions,ytdlp` in a terminal. The [README](../README.md#use-it) has the full command.

## Starting it on a computer with nothing installed

| Computer | What we did | Result |
|---|---|---|
| Windows 10, with Python hidden from it | Double-clicked `start.bat`, in a folder with a space and Arabic letters in its name | It fetched Python and everything else, and the browser opened after 4 min 29 s. We then processed both demo lectures in both languages |
| Ubuntu 24.04 without Python | `bash run.sh` | Ready after 3 min 5 s, and in 2 s the next time |
| Docker | `docker compose up --build` | An image of 743 MB, built in under a minute and a half. YouTube refused the captions of the first video, so it took 5 min 17 s, download of the speech model included |
| macOS | Not tested, we had no Mac | |

The app used up to 1.9 GB of memory while it was recognising speech.

## Accuracy of the transcripts

The share of words that differ from captions written by a person. Lower is better.

| Video | Words | YouTube's automatic captions | Our local model |
| --- | --- | --- | --- |
| [Saudi talk, 9 min](https://www.youtube.com/watch?v=lgyPlO5ydSU) | 1,070 | 18.6% | 16.3% |
| [Jordanian talk, 15 min](https://www.youtube.com/watch?v=pQSzrbIet8Q) | 1,787 | 29.0% | 29.9% |
| Both Arabic talks | 2,857 | 25.1% | 24.8% |
| [English lecture, 75 min](https://www.youtube.com/watch?v=jGwO_UgTS7I) | 13,127 | not measured | 16.1% (11.8% leaving out "um" and "uh") |

Read these as upper bounds. People who write captions leave out repetitions and false starts, and sometimes turn dialect into standard Arabic, so even a perfect machine would not score 0. [`tools/word_errors.py`](../tools/word_errors.py) repeats the measurement.

- **Arabic:** a quarter of the words differ with either free option, so listening again on the laptop costs minutes and gains nothing over YouTube's automatic captions. That is why automatic Arabic captions are accepted by default, with a note beside them. `ZUBDA_ARABIC_AUTO_CAPTIONS=escalate` changes that, and pays off once a stronger speech service has a key.
- **English:** half of the words missing from the lecture are "um" and "uh", and the longest gap in 75 minutes is eight words.
- **Timestamps:** in the same lecture, half of the lines made by speech recognition start within 0.5 seconds of the human captions, and 95% within 1.9 seconds.
- **Not covered:** Egyptian and Maghrebi dialect, noisy recordings, and several people talking at once.

## Quality of the translations

We drew passages at random from seven videos and sorted them by what a reader would take away. The judge was an AI model, not a linguist, so treat this as a first impression.

| Offline translation (OPUS-MT) | Passages | Meaning kept | Partly wrong | Lost |
|---|---|---|---|---|
| English to Arabic | 30 | 23 | 7 | 0 |
| Standard Arabic to English | 21 | 17 | 4 | 0 |
| Saudi and Egyptian dialect to English | 20 | 5 | 9 | 6 |

Dialect fails in telling ways: Saudi *abi* ("I want") was read as "my father". A large language model reads the whole passage, so it should do much better here. That is the best reason to add a key.

## Quality of the summaries

**Without a key** the key points are the speaker's own sentences, picked by an algorithm (examples [in English](samples/arabic-lecture-to-english.md) and [in Arabic](samples/english-lecture-to-arabic.md)). They can't be invented, but they can be dull: of 58 points in 11 videos, 41 made sense alone and said something the video is about (same judge as above). The Stanford lecture did worst, with 4 of 8, because much of it is about course rules.

**With a model** each key point must quote the transcript, and code looks the quote up before showing the point. We tried this with Qwen3.5, an open model of 2 billion parameters, on the same laptop. It is too small for the job, which made it a good test of the checks:

- **It translated its quotes.** Summarising an Arabic video in English, it quoted the speaker in English, so none of the quotes were in the transcript and the points were dropped. The request now ends by naming the language to quote in. In the last run all four quotes were real.
- **It changed word endings while copying.** Zubda now shows the words that were said, not the model's copy of them.
- **Asked for Arabic, it wrote English.** Zubda now refuses that, asks once more, and then moves on to the next model.
- **It invented a detail.** It had the speaker mention kangaroos, which never came up. That was in the opening paragraph, which is checked only for numbers and language.
- **It was slow.** The summary and translation of a 3-minute video took almost 7 minutes.

## Limits

- **The hosted services have not given a real answer yet.** Claude, Gemini, Groq, Cohere and Supadata need keys, and we had none. Their adapters follow the vendors' documentation, and their tests replay the formats described there. We also sent each service one request with a made-up key. All of them answered, and that showed one mistake, now fixed: Google reports a wrong key with code 400, not 401.
- **YouTube can refuse a home connection too.** It did so several times during the day, once for more than an hour. Results then take minutes instead of seconds.
- **Only the key points of a written summary are tied to a quote.** The opening paragraph is not checked sentence by sentence.
- **Offline translation of dialect is poor,** and nobody fluent in Arabic has reviewed any of the output.
- **Two Arabic talks are a small sample.** The accuracy figures show the order of magnitude, not a ranking.
- **One busy laptop, one video at a time.** We did not test many users at once.
