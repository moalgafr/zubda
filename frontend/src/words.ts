/** Every word on the page, in both languages. `ar` is typed against `en`, so none can go missing. */

import { createContext, useContext } from "react";
import type { Lang, Origin } from "./api";

const en = {
  tagline: "Any YouTube video, summarised in Arabic or English.",
  link: "YouTube link",
  linkHint: "Paste a YouTube link",
  go: "Summarise",
  notALink: "That doesn't look like a link to a YouTube video.",
  summaryIn: "Summary in",
  tryOne: "Or try one of these",
  recent: "Opened before",
  examples: {
    arabic: "Arabic news without captions",
    english: "English talk with captions",
    long: "Lecture longer than an hour",
    rain: "Rain, and no speech at all",
    private: "Private video",
  },
  otherUi: "العربية",
  pageLanguage: "Language of this page",
  toDay: "Switch to day colours",
  toNight: "Switch to night colours",
  home: "Zubda, start over",

  routesTitle: "How it gets the words",
  routesIntro:
    "Each video takes the first route that works. Switch one off to see which takes over. The optional ones join in once you add their key.",
  readGroup: "Read the captions",
  listenGroup: "Listen to the audio",
  routes: {
    captions: "YouTube captions",
    ytdlp: "yt-dlp captions",
    supadata: "Supadata",
    cohere: "Cohere Transcribe",
    groq: "Groq Whisper",
    gemini: "Gemini by link",
    local: "This computer",
  } as Record<string, string>,
  useRoute: (name: string) => `Use ${name}`,
  state: {
    off: "Switched off",
    nokey: "Optional",
    resting: (min: number) => `Resting for ${min} min`,
    ready: "Ready",
    next: "Next video goes here",
    running: "Trying now",
    ok: "Found the text",
    held: "Kept as a backup",
    waiting: "Not needed yet",
    unused: "Not needed",
  },
  noRoute: "No route is left. Switch one back on.",
  needKey: "Not in use without a key:",
  tryNow: "Try it now",
  why: {
    BLOCKED: "YouTube refused this server",
    QUOTA: "Quota used up",
    AUTH: "Key was rejected",
    TIMEOUT: "Took too long",
    UPSTREAM: "Service failed",
    NO_CAPTIONS: "No captions on this video",
    DISABLED: "Switched off",
    NOT_WANTED: "You asked to listen",
    SAME_UPSTREAM: "Same service, just refused",
    COOLING: "Resting after a refusal",
    UNSUPPORTED: "Can't handle this video",
    REJECTED: "Text failed the quality check",
    NO_SPEECH: "Heard no speech",
    CACHED: "Text saved earlier",
  } as Record<string, string>,

  steps: {
    queue: "Waiting for a free slot",
    probe: "Look up the video",
    transcript: "Get the words",
    translation: "Translate",
    summary: "Summarise",
  } as Record<string, string>,
  stop: "Stop",
  live: "Heard so far",

  textFrom: "Text from",
  origin: {
    captions: "YouTube captions",
    third_party_api: "Transcript service",
    speech_recognition: "Speech recognition",
  } as Record<Origin, string>,
  byMachine: "made automatically",
  byPeople: "written by people",
  by: (name: string) => `by ${name}`,
  here: "on this computer",
  took: "Time",
  cached: (first: string) => `from the cache; ${first} the first time`,
  reusedText: "text reused",
  cost: "Cost",
  howItRan: "How this ran",
  howHint: "The routes it tried, where the time went and what it cost",
  simulated: "Demonstration run with routes switched off. It isn't saved over the real result.",

  timeTitle: "Where the time went",
  costTitle: "What it cost",
  free: "Nothing. Every step ran on this computer or a free service.",
  total: "Total",
  hosted: (usd: string) => `On paid services this video would list at ${usd}.`,
  perDay: "Videos a day",
  perMonth: (usd: string) => `${usd} a month, if every video were like this one`,

  play: "Play the video",
  cannotEmbed: "YouTube doesn't let this video play here.",
  onYouTube: (time: string | null) => (time ? `Open on YouTube at ${time}` : "Open on YouTube"),
  timeline: "Position in the video",
  keyPoint: (time: string, title: string) => `Key point at ${time}: ${title}`,

  summary: "Summary",
  copy: "Copy the summary",
  copied: "Copied",
  inTranscript: "See it in the transcript",
  written: "Written by an AI model. Every point quotes what was said.",
  extractive: "These are the speaker's own sentences, chosen on this computer.",
  addKey: "Add a language-model key to get a written summary.",
  writeWithAi: "Write it with AI",
  modelFailed: (model: string, code: string) =>
    `${model} was asked for a summary but ${
      { AUTH: "rejected the key", QUOTA: "its limit or credit is used up", UPSTREAM: "could not be reached" }[code] ??
      "its answer was unusable"
    }.`,
  dropped: (n: number) =>
    n === 1
      ? "One suggested point was left out because it failed the check against the transcript."
      : `${n} suggested points were left out because they failed the check against the transcript.`,
  numbers: (list: string) => `Check against the video: ${list} was not found in the transcript.`,

  transcript: "Transcript",
  search: "Search the transcript",
  matches: (n: number) => (n === 1 ? "1 match" : `${n} matches`),
  follow: "Follow the video",
  view: { both: "Side by side", original: "Original", translation: "Translation" },
  download: "Download",
  formats: { srt: "Subtitles (SRT)", vtt: "Subtitles (VTT)", txt: "Plain text", md: "Notes (Markdown)", json: "Everything (JSON)" },
  original: "Original",
  translationFailed: "No translation:",
  translationPartial: "Some lines could not be translated.",
  flags: {
    arabic_auto: "YouTube made these Arabic captions by machine. In our tests, about one word in four differed from what a person wrote.",
    held: "The audio could not be fetched, so YouTube's automatic captions were kept.",
    sparse: "There is little speech in this video.",
    ends_early: "The text stops well before the video ends.",
  } as Record<string, string>,
  listenInstead: "Listen to the audio instead",

  again: "Try again",
  another: "Another video",
  tried: "What was tried",
};

type Words = typeof en;

const ar: Words = {
  tagline: "ملخص أي فيديو على يوتيوب، بالعربية أو الإنجليزية.",
  link: "رابط يوتيوب",
  linkHint: "الصق رابط يوتيوب",
  go: "لخّص الفيديو",
  notALink: "هذا لا يبدو رابط فيديو على يوتيوب.",
  summaryIn: "لغة الملخص",
  tryOne: "أو جرّب واحدًا من هذه",
  recent: "فُتحت من قبل",
  examples: {
    arabic: "خبر عربي بلا نص مرفق",
    english: "حديث إنجليزي مع نص مرفق",
    long: "محاضرة أطول من ساعة",
    rain: "صوت مطر بلا أي كلام",
    private: "فيديو خاص",
  },
  otherUi: "English",
  pageLanguage: "لغة هذه الصفحة",
  toDay: "التبديل إلى ألوان النهار",
  toNight: "التبديل إلى ألوان الليل",
  home: "زبدة، البدء من جديد",

  routesTitle: "كيف نصل إلى الكلام",
  routesIntro: "يسلك كل فيديو أول طريق ينجح. أوقف طريقًا لترى ما الذي يحل محله. أما الطرق الاختيارية فتنضم حين تضيف مفتاحها.",
  readGroup: "قراءة النص المرفق",
  listenGroup: "الاستماع إلى الصوت",
  routes: {
    captions: "نص يوتيوب",
    ytdlp: "النص عبر yt-dlp",
    supadata: "Supadata",
    cohere: "Cohere Transcribe",
    groq: "Groq Whisper",
    gemini: "Gemini بالرابط",
    local: "هذا الجهاز",
  },
  useRoute: (name) => `استخدام ${name}`,
  state: {
    off: "متوقف",
    nokey: "اختياري",
    resting: (min) => `يستريح ${min} د`,
    ready: "جاهز",
    next: "الفيديو التالي يمر من هنا",
    running: "يحاول الآن",
    ok: "وجد النص",
    held: "محفوظ احتياطًا",
    waiting: "لا حاجة إليه بعد",
    unused: "لم نحتج إليه",
  },
  noRoute: "لم يبقَ أي طريق. أعد تشغيل أحدها.",
  needKey: "لا تعمل دون مفتاح:",
  tryNow: "جرّبه الآن",
  why: {
    BLOCKED: "رفض يوتيوب هذا الخادم",
    QUOTA: "نفدت الحصة",
    AUTH: "رُفض المفتاح",
    TIMEOUT: "استغرق وقتًا طويلًا",
    UPSTREAM: "تعطلت الخدمة",
    NO_CAPTIONS: "لا نص مرفق بهذا الفيديو",
    DISABLED: "متوقف",
    NOT_WANTED: "طلبت الاستماع",
    SAME_UPSTREAM: "الخدمة نفسها رفضت للتو",
    COOLING: "يستريح بعد رفض",
    UNSUPPORTED: "لا يناسب هذا الفيديو",
    REJECTED: "لم يجتز النص فحص الجودة",
    NO_SPEECH: "لم يسمع كلامًا",
    CACHED: "نص محفوظ من قبل",
  },

  steps: {
    queue: "في انتظار دور",
    probe: "البحث عن الفيديو",
    transcript: "الحصول على الكلام",
    translation: "الترجمة",
    summary: "التلخيص",
  },
  stop: "إيقاف",
  live: "ما سُمع حتى الآن",

  textFrom: "مصدر النص",
  origin: {
    captions: "نص يوتيوب",
    third_party_api: "خدمة نصوص خارجية",
    speech_recognition: "التعرف على الكلام",
  },
  byMachine: "آلي",
  byPeople: "مكتوب يدويًا",
  by: (name) => `عبر ${name}`,
  here: "على هذا الجهاز",
  took: "الوقت",
  cached: (first) => `من الذاكرة، و${first} في المرة الأولى`,
  reusedText: "أُعيد استخدام النص",
  cost: "التكلفة",
  howItRan: "كيف تم ذلك",
  howHint: "الطرق التي جُرّبت، وأين ذهب الوقت، وكم كلّف",
  simulated: "تشغيل تجريبي مع إيقاف بعض الطرق، ولا يحل محل النتيجة الحقيقية.",

  timeTitle: "أين ذهب الوقت",
  costTitle: "كم كلّف",
  free: "لا شيء. تمت كل الخطوات على هذا الجهاز أو عبر خدمة مجانية.",
  total: "المجموع",
  hosted: (usd) => `سعر هذا الفيديو على الخدمات المدفوعة ${usd}.`,
  perDay: "عدد الفيديوهات يوميًا",
  perMonth: (usd) => `${usd} شهريًا لو كانت كل الفيديوهات مثل هذا`,

  play: "تشغيل الفيديو",
  cannotEmbed: "لا يسمح يوتيوب بتشغيل هذا الفيديو هنا.",
  onYouTube: (time) => (time ? `افتحه على يوتيوب عند ${time}` : "افتحه على يوتيوب"),
  timeline: "الموضع في الفيديو",
  keyPoint: (time, title) => `نقطة عند ${time}: ${title}`,

  summary: "الملخص",
  copy: "نسخ الملخص",
  copied: "نُسخ",
  inTranscript: "شاهده في النص",
  written: "كتبها نموذج ذكاء اصطناعي. كل نقطة تقتبس ما قيل فعلًا.",
  extractive: "هذه جمل المتحدث نفسه، اختيرت على هذا الجهاز.",
  addKey: "أضف مفتاح نموذج لغوي لتحصل على ملخص مكتوب.",
  writeWithAi: "اكتبه بالذكاء الاصطناعي",
  modelFailed: (model, code) =>
    `طُلب الملخص من ${model}، لكن ${
      { AUTH: "المفتاح مرفوض", QUOTA: "الرصيد أو الحد المسموح نفد", UPSTREAM: "الوصول إليه تعذّر" }[code] ??
      "إجابته لم تكن صالحة"
    }.`,
  dropped: (n) =>
    n === 1
      ? "استُبعدت نقطة مقترحة لأنها لم تجتز المطابقة مع النص."
      : n === 2
        ? "استُبعدت نقطتان مقترحتان لأنهما لم تجتازا المطابقة مع النص."
        : `استُبعدت ${n} ${n <= 10 ? "نقاط مقترحة" : "نقطة مقترحة"} لأنها لم تجتز المطابقة مع النص.`,
  numbers: (list) => `راجع الفيديو: لم نجد ${list} في النص.`,

  transcript: "النص",
  search: "ابحث في النص",
  matches: (n) => (n === 1 ? "نتيجة واحدة" : n === 2 ? "نتيجتان" : `${n} ${n >= 3 && n <= 10 ? "نتائج" : "نتيجة"}`),
  follow: "متابعة الفيديو",
  view: { both: "جنبًا إلى جنب", original: "الأصل", translation: "الترجمة" },
  download: "تنزيل",
  formats: { srt: "ترجمة مصاحبة (SRT)", vtt: "ترجمة مصاحبة (VTT)", txt: "نص عادي", md: "ملاحظات (Markdown)", json: "كل شيء (JSON)" },
  original: "الأصل",
  translationFailed: "لا توجد ترجمة:",
  translationPartial: "تعذرت ترجمة بعض الأسطر.",
  flags: {
    arabic_auto: "كتب يوتيوب هذا النص العربي آليًا. في اختباراتنا اختلفت كلمة من كل أربع تقريبًا عما كتبه إنسان.",
    held: "تعذر جلب الصوت، فأبقينا نص يوتيوب الآلي.",
    sparse: "الكلام في هذا الفيديو قليل.",
    ends_early: "يتوقف النص قبل نهاية الفيديو بكثير.",
  },
  listenInstead: "استمع إلى الصوت بدلًا منه",

  again: "إعادة المحاولة",
  another: "فيديو آخر",
  tried: "ما الذي جُرّب",
};

const WORDS: Record<Lang, Words> = { en, ar };

/** "claude-opus-5-6" reads better as "Claude Opus 5.6", and "Qwen3-4B-Instruct-2507" as "Qwen3 4B". */
export const modelName = (id: string) =>
  /^(claude|gemini)-/.test(id)
    ? id
        .replace(/(\d)-(?=\d)/g, "$1.")
        .split("-")
        .map((x) => x[0].toUpperCase() + x.slice(1))
        .join(" ")
    : id.replace(/^(Qwen[\d.]+)-(\d+B)\b.*/, "$1 $2");

/** The server describes its progress in English. These are the phrases it uses. */
const NOTES: [RegExp, string][] = [
  [/^Asking YouTube/, "نسأل يوتيوب عن الفيديو"],
  [/^Translating the summary/, "ترجمة الملخص"],
  [/^Another run/, "معالجة أخرى تستخرج كلام هذا الفيديو الآن"],
  [/^Fetching the audio/, "جلب الصوت"],
  [/^Reading the audio/, "قراءة الصوت"],
  [/^Finding where people speak/, "تحديد مواضع الكلام"],
  [/^Loading/, "تحميل النموذج"],
  [/^Downloading .*\((\d+) MB\)/, "تنزيل النموذج مرة واحدة ($1 م.ب)"],
  [/^Identifying the language/, "التعرف على اللغة"],
  [/^Waiting/, "في انتظار انتهاء فيديو آخر"],
  [/^Continuing/, "نتابع من حيث توقفت المعالجة"],
  [/^about (\d+) min left/, "بقي نحو $1 د"],
  [/^about (\d+) s left/, "بقي نحو $1 ث"],
  [/^Sending (\d+) parts to (.+)/, "إرسال $1 أجزاء إلى $2"],
  [/^Gemini is listening/, "يستمع Gemini إلى الفيديو"],
  [/^(?:Recognised|Listened to|Translated|Summarising part) (\d+) of (\d+)/, "$1 من $2"],
  [/^(?:Translating|Summarising) with (.+)/, "باستخدام $1"],
  [/^Choosing the most central/, "اختيار أهم الجمل"],
  [/^Adding points/, "إضافة نقاط من النص نفسه"],
];

export function note(text: string, ui: Lang): string {
  if (ui === "en" || !text) return text;
  for (const [pattern, arabic] of NOTES) {
    const found = pattern.exec(text);
    // Only what the phrase picks up is kept, so no English is left at the end of the line.
    if (found) return arabic.replace(/\$(\d)/g, (_, i) => found[i]);
  }
  return "";
}

export function format(ui: Lang) {
  const locale = ui === "ar" ? "ar-u-nu-latn" : "en";
  const number = new Intl.NumberFormat(locale, { maximumFractionDigits: 1 });
  const names = new Intl.DisplayNames([locale], { type: "language" });
  const unit = ui === "ar" ? { ms: "م.ث", s: "ث", min: "د", h: "س" } : { ms: "ms", s: "s", min: "min", h: "h" };
  return {
    number: (n: number) => number.format(n),
    /** An amount of time: 9 ms, 3.2 s, 3 min 12 s. */
    span(ms: number): string {
      if (ms < 1000) return `${Math.round(ms)} ${unit.ms}`;
      if (ms < 59_950) return `${number.format(ms / 1000)} ${unit.s}`;
      const s = Math.round(ms / 1000);
      const h = Math.floor(s / 3600);
      const m = Math.floor((s % 3600) / 60);
      return h ? `${h} ${unit.h} ${m} ${unit.min}` : `${m} ${unit.min} ${s % 60} ${unit.s}`;
    },
    /** Dollars, with enough digits to tell small sums apart. */
    usd(n: number): string {
      if (n === 0) return "$0";
      if (n >= 100) return `$${Math.round(n).toLocaleString("en")}`;
      return `$${n.toFixed(n >= 1 ? 2 : n >= 0.01 ? 3 : 4)}`;
    },
    language(code: string): string {
      try {
        return names.of(code) ?? code;
      } catch {
        return code;
      }
    },
  };
}

/** A position in a video: 0:05, 12:35, 1:15:20. */
export function clock(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const pad = (n: number) => String(n).padStart(2, "0");
  return h ? `${h}:${pad(m)}:${pad(s % 60)}` : `${m}:${pad(s % 60)}`;
}

export const direction = (lang: string) => (/^(ar|fa|ur|he|yi|ps|sd|ug)\b/.test(lang) ? "rtl" : "ltr");

export const Ui = createContext<Lang>("en");

export function useWords() {
  const ui = useContext(Ui);
  return { ui, w: WORDS[ui], f: format(ui) };
}
