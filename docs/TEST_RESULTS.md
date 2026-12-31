# Test results

16 videos, tested on 30 and 31 December 2026 on a laptop from 2017 with two cores, 8 GB of memory and no graphics card.

- **Result.** All eleven videos with speech ended with a transcript and a summary, translated where needed. The other five stopped with the right reason.
- **Time.** An 18-minute talk with captions takes about half a minute. Without captions, a run takes a quarter to half of the video's length.
- **Cost.** Every run was free.
- **Weakest part.** The offline translation of Arabic dialect.

## Time and cost

| Video | Length | Output | Text from | Time | With paid services |
| --- | --- | --- | --- | --- | --- |
| [English talk](https://www.youtube.com/watch?v=arj7oStGLkU) | 14 min | Arabic | human captions | 8.9 s | $0.01 |
| [English talk](https://www.youtube.com/watch?v=arj7oStGLkU) | 14 min | Arabic | speech model (YouTube refused) | 4 min 34 s | $0.04 |
| [Arabic talk](https://www.youtube.com/watch?v=lgyPlO5ydSU) | 9 min | English | human captions | 27.9 s | $0.02 |
| [Arabic talk](https://www.youtube.com/watch?v=foBHMKhSHu4) | 18 min | English | automatic captions | 34.6 s | $0.02 |
| [Arabic news report](https://www.youtube.com/watch?v=r_Yrf3KmgdU) | 3 min | English | speech model (no captions) | 1 min 43 s | $0.01 |
| [Arabic talk in Egyptian dialect](https://www.youtube.com/watch?v=Dgj9fQYbCZY) | 13 min | English | speech model (no captions) | 5 min 58 s | $0.04 |
| [Arabic talk](https://www.youtube.com/watch?v=now2Yu5WduU) | 8 min | Arabic | speech model (no captions) | 2 min 56 s | $0.02 |
| [English talk](https://www.youtube.com/watch?v=dh0pJdgY6Lc) | 3 min | Arabic | speech model (no captions) | 1 min 52 s | $0.01 |
| [Arabic lecture in demo.html](https://www.youtube.com/watch?v=HLDiiaXmg5o) | 3 min | English | speech model (YouTube refused) | 86.1 s | $0.01 |
| [English lecture in demo.html](https://www.youtube.com/watch?v=6W0MHZ4jb4A) | 12 min | Arabic | speech model (YouTube refused) | 4 min 23 s | $0.04 |
| [Arabic podcast over an hour](https://www.youtube.com/watch?v=6GI89f8TuCc) | 75 min | Arabic | human captions | 3.1 s | $0.02 |
| [English lecture over an hour](https://www.youtube.com/watch?v=jGwO_UgTS7I) | 75 min | Arabic | human captions | 3 min 39 s | $0.11 |
| [The same lecture](https://www.youtube.com/watch?v=jGwO_UgTS7I) | 75 min | English | speech model (captions off) | 19 min 57 s | $0.12 |

A repeated request takes 1 to 15 milliseconds. The last column is the cost with Cohere and Gemini 3.5 Flash-Lite instead of the free models.

| Video | Ends with | After |
| --- | --- | --- |
| [Rain](https://www.youtube.com/watch?v=vw8WxcIoixY) | `NO_SPEECH` | 10.4 s |
| [Private](https://www.youtube.com/watch?v=yZIXLfi8CZQ) | `VIDEO_PRIVATE` | 0.7 s |
| [Removed](https://www.youtube.com/watch?v=6SJNVb0GnPI) | `VIDEO_REMOVED` | 0.5 s |
| [Age-restricted](https://www.youtube.com/watch?v=HtVdAasjOgU) | `AGE_RESTRICTED` | 0.7 s |
| [Does not exist](https://www.youtube.com/watch?v=Q39EVAstoRM) | `VIDEO_NOT_FOUND` | 0.4 s |

[runs.json](evidence/runs.json) has every number, and [`tools/matrix.py`](../tools/matrix.py) repeats the runs.

## Fallbacks

Seven routes lead to the transcript, so there are six fallbacks. They switch automatically.

| Failure | What happens | Seen |
|---|---|---|
| YouTube refuses the captions | Speech recognition takes over | Live, several times |
| The video has no captions | Speech recognition takes over | Live, in five videos |
| A route hangs, crashes or returns rubbish | The next route takes over | In automated tests |
| The AI model fails | The next model takes over, then the offline method | In automated tests, and live |
| Every route fails | The run ends with the reasons and no summary | Live, with routes switched off |
| Zubda is closed during a run | It continues from the last finished part | Live |

## Transcript

The share of words that differ from captions written by people:

| Video | YouTube's automatic captions | Speech model |
| --- | --- | --- |
| [Saudi talk, 9 min](https://www.youtube.com/watch?v=lgyPlO5ydSU) | 18.6% | 16.3% |
| [Jordanian talk, 15 min](https://www.youtube.com/watch?v=pQSzrbIet8Q) | 29.0% | 29.9% |
| [English lecture, 75 min](https://www.youtube.com/watch?v=jGwO_UgTS7I) | not measured | 16.1% |

In Arabic both are equally good, so Zubda takes the automatic captions, which are much faster. [`tools/word_errors.py`](../tools/word_errors.py) repeats the measurement.

## Translation

Passages that kept their meaning, judged by an AI model and not by a linguist:

| Direction | OPUS-MT, the default | Qwen3 4B, optional |
|---|---|---|
| English to Arabic | 23 of 30 | 1 of 14 |
| Standard Arabic to English | 16 of 21 | 10 of 11 |
| Arabic dialect to English | 3 of 20 | 10 of 20 |

With Qwen3 4B connected, Zubda uses it for English and stays with OPUS-MT for Arabic.

## Summary

- **Without an AI model,** the key points are the speaker's own sentences. 41 of 58 made sense alone and said something the video is about.
- **With an AI model,** code checks the quote, the numbers and the language of every key point, and drops it if one is wrong. Qwen3 4B took 9 to 17 minutes for each lecture in `demo.html`.

## Limitations

- The hosted services answered a call with an invalid key, but were not tested with real ones.
- YouTube can refuse a home connection too, once for more than an hour. A result then takes minutes.
- Arabic dialect is translated poorly offline. Of 16 Egyptian sentences with a "not", 7 lost it.
- Some mistakes pass every check. One Arabic title in the demo says "less dark" where the model had written "darker".
- The opening paragraph of a summary is checked only for numbers and language.
- Only two Arabic talks were measured, and nobody fluent in Arabic has reviewed the output.
- Not tested: several users at once, and macOS.
