# Test results

16 videos were tested on 30 and 31 December 2026, on a laptop from 2017 with two cores, 8 GB of memory and no graphics card. All eleven videos with speech ended with a transcript, a translation and a summary, two of them longer than an hour. The other five stopped with the right reason and no summary.

- **Time.** An 18-minute talk with captions takes about half a minute. Without captions, speech recognition takes a quarter to half of the video's length.
- **Cost.** Every run was free.
- **Weakest part.** The offline translation of Arabic dialect.

[`tools/matrix.py`](../tools/matrix.py) repeats the runs, and [runs.json](evidence/runs.json) has every number.

## Videos with speech

| Video | Length | Output | Text from | Time | With paid services |
| --- | --- | --- | --- | --- | --- |
| [English talk, captions by people](https://www.youtube.com/watch?v=arj7oStGLkU) | 14.1 min | Arabic | human captions | 8.9 s | $0.01 |
| [English talk, captions by people](https://www.youtube.com/watch?v=arj7oStGLkU); YouTube refused the captions | 14.1 min | Arabic | speech model | 4 min 34 s | $0.04 |
| [Arabic talk, captions by people](https://www.youtube.com/watch?v=lgyPlO5ydSU) | 9.0 min | English | human captions | 27.9 s | $0.02 |
| [Arabic talk, automatic captions only](https://www.youtube.com/watch?v=foBHMKhSHu4) | 18.0 min | English | automatic captions | 34.6 s | $0.02 |
| [Arabic news report, no captions](https://www.youtube.com/watch?v=r_Yrf3KmgdU) | 3.3 min | English | speech model | 1 min 43 s | $0.01 |
| [Arabic talk in Egyptian dialect, no captions](https://www.youtube.com/watch?v=Dgj9fQYbCZY) | 12.6 min | English | speech model | 5 min 58 s | $0.04 |
| [Arabic talk, no captions, answered in Arabic](https://www.youtube.com/watch?v=now2Yu5WduU) | 7.5 min | Arabic | speech model | 2 min 56 s | $0.02 |
| [English talk, no captions](https://www.youtube.com/watch?v=dh0pJdgY6Lc) | 3.3 min | Arabic | speech model | 1 min 52 s | $0.01 |
| [Arabic lecture in demo.html, automatic captions only](https://www.youtube.com/watch?v=HLDiiaXmg5o); YouTube refused the captions | 3.4 min | English | speech model | 86.1 s | $0.01 |
| [English lecture in demo.html, captions by people](https://www.youtube.com/watch?v=6W0MHZ4jb4A); YouTube refused the captions | 11.8 min | Arabic | speech model | 4 min 23 s | $0.04 |
| [English lecture over an hour, captions by people](https://www.youtube.com/watch?v=jGwO_UgTS7I) | 75.3 min | Arabic | human captions | 3 min 39 s | $0.11 |
| [Arabic podcast over an hour, captions by people](https://www.youtube.com/watch?v=6GI89f8TuCc) | 74.9 min | Arabic | human captions | 3.1 s | $0.02 |
| [The same lecture, caption routes switched off](https://www.youtube.com/watch?v=jGwO_UgTS7I) | 75.3 min | English | speech model | 19 min 57 s | $0.12 |

A repeated request takes 1 to 15 milliseconds. The last column is the cost with Cohere and Gemini 3.5 Flash-Lite instead of the free models. When YouTube refused the captions, Zubda switched to speech recognition by itself.

## With an AI model on the same laptop

The runs above used no AI model to translate and summarise. The four texts in `demo.html` were written by [Qwen3 4B](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507), a free model. It writes better, but is slow without a graphics card. [`.env.example`](../.env.example) explains the setup.

| Video | Length | Output | Text from | Time |
| --- | --- | --- | --- | --- |
| [Arabic lecture](https://www.youtube.com/watch?v=HLDiiaXmg5o) | 3.4 min | English | speech model | 12 min 7 s |
| [Arabic lecture](https://www.youtube.com/watch?v=HLDiiaXmg5o) | 3.4 min | Arabic | speech model | 9 min 29 s |
| [English lecture](https://www.youtube.com/watch?v=6W0MHZ4jb4A) | 11.8 min | Arabic | human captions | 16 min 47 s |
| [English lecture](https://www.youtube.com/watch?v=6W0MHZ4jb4A) | 11.8 min | English | human captions | 17 min 22 s |

## Videos that can't be summarised

| Video | Ends with | After |
| --- | --- | --- |
| [Rain, no speech](https://www.youtube.com/watch?v=vw8WxcIoixY) | `NO_SPEECH` | 10.4 s |
| [Private](https://www.youtube.com/watch?v=yZIXLfi8CZQ) | `VIDEO_PRIVATE` | 0.7 s |
| [Removed](https://www.youtube.com/watch?v=6SJNVb0GnPI) | `VIDEO_REMOVED` | 0.5 s |
| [Age-restricted](https://www.youtube.com/watch?v=HtVdAasjOgU) | `AGE_RESTRICTED` | 0.7 s |
| [Does not exist](https://www.youtube.com/watch?v=Q39EVAstoRM) | `VIDEO_NOT_FOUND` | 0.4 s |

## Fallbacks

There are seven routes to the transcript, so six fallbacks. They switch automatically.

| Failure | What happens | Seen |
|---|---|---|
| YouTube refuses the captions | Speech recognition takes over, and YouTube is left alone for 15 minutes | Live, several times |
| The video has no captions | Speech recognition takes over | Live, in five videos |
| A route hangs, crashes or returns rubbish | The next route takes over | In tests |
| A key is wrong or used up | Only that service is paused | In tests |
| The AI model fails or answers in the wrong language | It is asked again, then the next model, then the offline method | In tests, and live with a small model |
| Every route fails | The run ends with the reasons, and no summary | Live, with routes switched off |
| Zubda is closed in the middle of a video | It continues from the last finished part | Live, with the same text in the end |

## Setup on a new computer

| System | Result |
|---|---|
| Windows 10 without Python | `start.bat`: ready after 4 min 29 s |
| Ubuntu 24.04 without Python | `bash run.sh`: ready after two to three minutes |
| Docker | Built in under a minute and a half |
| macOS | Not tested |

## Transcript accuracy

The share of words that differ from captions written by people. Lower is better.

| Video | YouTube's automatic captions | Speech model |
| --- | --- | --- |
| [Saudi talk, 9 min](https://www.youtube.com/watch?v=lgyPlO5ydSU) | 18.6% | 16.3% |
| [Jordanian talk, 15 min](https://www.youtube.com/watch?v=pQSzrbIet8Q) | 29.0% | 29.9% |
| Both Arabic talks | 25.1% | 24.8% |
| [English lecture, 75 min](https://www.youtube.com/watch?v=jGwO_UgTS7I) | not measured | 16.1%, or 11.8% without "um" and "uh" |

In Arabic both are equally good, so Zubda takes the automatic captions, which are much faster. People also tidy up what they write down, so the real errors are fewer. In the English lecture, 95% of the lines start within two seconds of the right moment. [`tools/word_errors.py`](../tools/word_errors.py) repeats the measurement.

## Translation quality

An AI model judged these passages, not a linguist, so the figures are a first impression.

| Translation | Passages | Meaning kept | Partly wrong | Lost |
|---|---|---|---|---|
| English to Arabic, OPUS-MT | 30 | 23 | 7 | 0 |
| English to Arabic, Qwen3 4B | 14 | 1 | 10 | 3 |
| Standard Arabic to English, OPUS-MT | 21 | 16 | 5 | 0 |
| Standard Arabic to English, Qwen3 4B | 11 | 10 | 1 | 0 |
| Arabic dialect to English, OPUS-MT | 20 | 3 | 13 | 4 |
| Arabic dialect to English, Qwen3 4B | 20 | 10 | 10 | 0 |

- **Into English, Qwen3 4B is better,** most of all for dialect.
- **Into Arabic, OPUS-MT is better,** so Zubda uses it there. The small AI model left out half of some passages.
- **Checks catch many mistakes.** A translation that is much too short is refused. A sentence the translator is lost in is tried again, or stays in the original.
- **Some get through.** Of 16 Egyptian sentences with *ma…sh* ("not"), 7 lost their "not".

## Summary quality

**Without an AI model** the key points are the speaker's own sentences. They can't be invented, but they can be dull: 41 of 58 points made sense alone and said something the video is about.

**With an AI model** every key point must quote the transcript. Code looks for the quote, the numbers and the language, and drops the point if something is wrong. A small model loses track of a long text, so it gets the text in parts.

**Some mistakes pass every check.** In the demo, one Arabic title says "less dark" where the model had written "darker". One passage says that mitochondria divide "during cell division", where the speaker said "independently of it".

## Limitations

- **The hosted services have not been tested with real keys.** Each one was called with an invalid key and answered.
- **YouTube can refuse a home connection too,** once for more than an hour. A result then takes minutes instead of seconds.
- **The opening paragraph of a summary** is checked only for numbers and language, not sentence by sentence.
- **Dialect is translated poorly offline,** and nobody fluent in Arabic has reviewed the output.
- **Two Arabic talks are a small sample.** Egyptian and Maghrebi speech, noise and several speakers at once are not measured.
- **One laptop, one video at a time.** Many users at once were not tested.
