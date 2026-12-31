# Test results

**In short.** We ran 16 videos: eleven with speech, five that can't be summarised. All eleven came back with a transcript, a translation and a summary, whether they had captions or not, including two of 75 minutes. The other five ended with the right reason and no summary. With captions, an 18-minute talk takes about half a minute. Without them, listening takes between a quarter and half of the video's length on an old laptop. Asking again takes a few milliseconds. Everything here ran without an API key and cost nothing. The weakest part is the offline translation of Arabic dialect. A free AI model on the same laptop did much better there, and it writes better summaries. It is worse at translating into Arabic, though, and it needs minutes for what the offline method does in seconds.

## How we tested

On a 2017 laptop (Intel Core i5-7300U with two cores, 8 GB of memory, no graphics card) with a home internet connection, on 30 December 2026. Each video ran once without the cache and was then asked for again. The runs with an AI model followed on 30 and 31 December. [`tools/matrix.py`](../tools/matrix.py) repeats the runs, and [evidence/runs.json](evidence/runs.json) holds the raw numbers, including every route that was tried.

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

The English talk appears twice because YouTube refused our caption requests the second time. Zubda then listened to the audio without being told to. The two demo lectures have captions as well, but YouTube was refusing us again when we measured them. The next section has their runs with an AI model, which are the ones in `demo.html`. The last row is the slowest run: speech recognition on a lecture of 75 minutes, while other programs were busy on the same laptop.

After the first runs we improved how key points are chosen without a key. That step takes less than a second and returns as many points as before, so the times still hold. We also improved the offline translator. Measured again on the same nine videos, it took 6 min 53 s in total instead of 6 min 30 s, and the Arabic ones account for the difference. What is said about quality further down is about the final version.

## The demo lectures with an AI model

The runs above used no AI model for translation and summary. The summaries in `demo.html` come from one: [Qwen3 4B](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507), free and open, on the same laptop ([how to set it up](../README.md#a-free-ai-model-on-your-own-computer)). It also translated the Arabic lecture. For the English lecture in Arabic it wrote the summary in English, and OPUS-MT put that and the transcript into Arabic, because the model's own translations into Arabic [were worse](#quality-of-the-translations).

| Video | Length | Output | Text from | Transcript | Summary | Translation | Total |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [Arabic lecture](https://www.youtube.com/watch?v=HLDiiaXmg5o) | 3.4 min | English | speech recognition | 1 min 28 s | 6 min 23 s | 4 min 16 s | 12 min 7 s |
| [Arabic lecture](https://www.youtube.com/watch?v=HLDiiaXmg5o) | 3.4 min | Arabic | speech recognition | 1 min 35 s | 7 min 53 s | not needed | 9 min 29 s |
| [English lecture](https://www.youtube.com/watch?v=6W0MHZ4jb4A) | 11.8 min | Arabic | human captions | 7 s | 16 min 0 s | 39 s | 16 min 47 s |
| [English lecture](https://www.youtube.com/watch?v=6W0MHZ4jb4A) | 11.8 min | English | human captions | 2 s | 17 min 19 s | not needed | 17 min 22 s |

Without a graphics card the model reads about 16 tokens a second and writes two or three. YouTube was answering again by then, so the English lecture has the captions that people wrote. The Arabic one has only automatic captions. There we let Zubda listen for itself (`ZUBDA_ARABIC_AUTO_CAPTIONS=escalate`), so the demo shows both ways to the text. All four are the first texts that the final version made, not the best of several.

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
| Zubda is closed in the middle of a video | Started again, it goes on from the last finished part | Live: closed by force after 41% of a 12.6-minute talk. The finished text was the same, line for line, as without the interruption |

To see it yourself, switch routes off in the browser, or use `--without captions,ytdlp` in a terminal. The [README](../README.md#use-it) has the full command.

## Starting it on a computer with nothing installed

| Computer | What we did | Result |
|---|---|---|
| Windows 10, with Python hidden from it | Double-clicked `start.bat`, in a folder with a space and Arabic letters in its name | It fetched Python and everything else, and the browser opened after 4 min 29 s. We then processed both demo lectures in both languages |
| Ubuntu 24.04 without Python | `bash run.sh` | Ready after two to three minutes, and in 2 s the next time |
| Windows and Ubuntu, with a wrong checksum put in on purpose | Started both ways | The start script deleted the Python it had fetched, and said why |
| Docker | `docker compose up --build` | An image of 743 MB, built in under a minute and a half. YouTube refused the captions of the first video, so it took 5 min 17 s, download of the speech model included |
| macOS | We had no Mac, so only the download was checked | The Python for Macs matches its checksum |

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
| Standard Arabic to English | 21 | 16 | 5 | 0 |
| Saudi and Egyptian dialect to English | 20 | 3 | 13 | 4 |

Then we gave some passages to Qwen3 4B as well: the 20 in dialect, and those of the two demo lectures. We stopped it after 14 passages of the English lecture, because the answer was clear.

| The same passages, both translators | Passages | Meaning kept | Partly wrong | Lost |
|---|---|---|---|---|
| Dialect to English, OPUS-MT | 20 | 3 | 13 | 4 |
| Dialect to English, Qwen3 4B | 20 | 10 | 10 | 0 |
| Standard Arabic to English, OPUS-MT | 11 | 7 | 4 | 0 |
| Standard Arabic to English, Qwen3 4B | 11 | 10 | 1 | 0 |
| English to Arabic, OPUS-MT | 14 | 8 | 6 | 0 |
| English to Arabic, Qwen3 4B | 14 | 1 | 10 | 3 |

- **Into English the AI model is better, most of all for dialect.** OPUS-MT sees one sentence at a time and picks the wrong sense of a word: Saudi *abi* ("I want") became "my father", and an Egyptian car became "Arabic". The model sees the lines around it. It needed 23 seconds for each passage of the Arabic lecture, though, where OPUS-MT needs one.
- **Into Arabic the small model is worse.** It left out half or more of three passages, called the wick "wax" and the wax "oil", and turned "capillary action" into "standard effect". OPUS-MT makes mistakes too, but every sentence is there. So with `ZUBDA_OPENAI_SMALL=true`, turning English into Arabic is left to OPUS-MT.
- **A missing sentence can be noticed.** Those three translations had less than 0.4 times the length of the original. In 520 lines by OPUS-MT the lowest was 0.58. Zubda refuses anything below 0.45, asks once more, and then uses the next translator.
- **So can an invented one.** Now and then OPUS-MT loses the sense of a sentence and writes something else: a line about a candle's cup came back as one about who had narrated something from whom. Its own confidence gives that away. Zubda translates such a sentence again, also together with the one beside it. In nine videos, 42 of 1,546 sentences were doubtful, and after that only 3. If the model stays lost, the line is left in the original language.
- **And so can a lost "not".** OPUS-MT doesn't know *mo*, the Gulf word for "not", and says the opposite without any doubt: "everyone finds out I'm fine" for a man who said he wasn't. In the Saudi talk this turned 13 of 18 lines around. Zubda now gives the translator the standard word instead, and all 18 are right. It also looks for a "not" that went missing in any other line (3 of 223 in nine videos), takes the next best answer that has it, and otherwise leaves the line in the original. One form still slips through: of 16 Egyptian sentences with *ma…sh*, 7 lost their "not".
- **Cut sentences did harm.** People who write captions break a line where there is no more room, so in the English lecture 20 of 31 passages stopped in the middle of a sentence. Now none does, and in our other three videos with full stops in their captions the number fell from 42 to 11. The translator also got at most 24 words at a time, and half a sentence then said that no law governs any part of the universe. Now sentences of up to 40 words stay whole. We compared 98 long ones both ways, and nearly all read better.

In the whole English lecture, as `demo.html` shows it, OPUS-MT kept the meaning in 26 of 38 passages and part of it in 12. Its worst mistakes come from words with two meanings: "blow a candle out" became "blow a candle up", and the lighted match a football match.

## Quality of the summaries

**Without a model** the key points are the speaker's own sentences, picked by an algorithm (examples [in English](samples/arabic-lecture-to-english-without-ai.md) and [in Arabic](samples/english-lecture-to-arabic-without-ai.md)). They can't be invented, but they can be dull: of 58 points in 11 videos, 41 made sense alone and said something the video is about (same judge as above). The Stanford lecture did worst, with 3 of 8, because much of it is about course rules.

**With a model** each key point must quote the transcript. Code looks the quote up, and also checks the point's numbers and language, before showing it. A small model needs more guidance than a large one. What went wrong with Qwen3 4B, and what we changed:

- **It stopped early.** All four points of the Arabic lecture came from its first half, and asking again for the whole of it hardly helped. Now it is asked for one point from each stretch, and for the paragraph last. The points in the demo come from 1, 13, 43 and 91% of the lecture, and the paragraph reaches its end.
- **It lost track of 12 minutes of text.** Given the English lecture in one piece, it took all five points from the first two minutes, called the wax "oil", and wrote a title that said the opposite of its detail. Now a small model gets a long text in parts, and every part contributes a point.
- **Its headlines were too much for the translator.** "Aesthetics Harm Functionality" became three Arabic words that make no sense together. Now the model is asked for complete sentences as titles.
- **Simple words didn't help.** For a while the model also rewrote its finished summary in short, plain sentences before OPUS-MT translated it. When we had improved OPUS-MT, we compared 20 such sentences with the originals: the original came out better in 10, the plain one in 5, and 5 were equally good. So that step is gone, which also saves three minutes on the laptop.
- **Some mistakes get past every check.** In the demo, one Arabic title calls the lower part of the flame "less dark" where the model had written "darker". And one passage says that mitochondria divide "during cell division", where the speaker said "independently of it".

Before that we tried Qwen3.5 with 2 billion parameters. It is too small for the job, which made it a good test of the checks:

- **It translated its quotes.** Summarising an Arabic video in English, it quoted the speaker in English, so none of the quotes were in the transcript and the points were dropped. The request now ends by naming the language to quote in. In the last run all four quotes were real.
- **It changed word endings while copying.** Zubda now shows the words that were said, not the model's copy of them.
- **Asked for Arabic, it wrote English.** Zubda now refuses that, asks once more, and then moves on to the next model.
- **It invented a detail.** It had the speaker mention kangaroos, which never came up. That was in the opening paragraph, which is checked only for numbers and language.

## Limits

- **The hosted services have not given a real answer yet.** Claude, Gemini, Groq, Cohere and Supadata need keys, and we had none. Their adapters follow the vendors' documentation, and their tests replay the formats described there. We also sent each service one request with a made-up key. All of them answered, and that showed one mistake, now fixed: Google reports a wrong key with code 400, not 401.
- **YouTube can refuse a home connection too.** It did so several times during the day, once for more than an hour. Results then take minutes instead of seconds.
- **Only the key points of a written summary are tied to a quote.** The opening paragraph is not checked sentence by sentence.
- **Offline translation of dialect is poor,** and nobody fluent in Arabic has reviewed any of the output.
- **Two Arabic talks are a small sample.** The accuracy figures show the order of magnitude, not a ranking.
- **One busy laptop, one video at a time.** We did not test many users at once.
