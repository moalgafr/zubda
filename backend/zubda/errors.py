"""Typed failures.

Two families, because they lead to different behaviour:

* ``VideoError``  - the *video* cannot be processed (private, removed, silent...).
  It ends the run. No route can fix it and nothing may be summarised.
* ``SourceError`` - one *route* failed (blocked, out of quota, no key...).
  The router records it and moves on to the next route.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Message:
    title_en: str
    help_en: str
    title_ar: str
    help_ar: str
    http: int = 422
    #: How long the answer may be served from the negative cache, in seconds.
    cache_s: int = 0


VIDEO_ERRORS: dict[str, Message] = {
    "INVALID_URL": Message(
        "That isn't a YouTube video link",
        "Paste the link to a single video, a Short or a finished live stream.",
        "هذا ليس رابط فيديو على يوتيوب",
        "الصق رابط فيديو واحد أو Short أو بث مباشر منتهٍ.",
        http=400,
    ),
    "VIDEO_PRIVATE": Message(
        "This video is private",
        "Only people its owner invited can watch it, so there is nothing we can read.",
        "هذا الفيديو خاص",
        "لا يشاهده إلا من دعاهم صاحبه، لذلك لا يوجد ما يمكننا قراءته.",
        cache_s=600,
    ),
    "VIDEO_REMOVED": Message(
        "This video has been removed",
        "YouTube no longer serves it, so there is nothing to transcribe.",
        "تم حذف هذا الفيديو",
        "لم يعد يوتيوب يعرضه، لذلك لا يوجد ما يمكن تفريغه.",
        cache_s=3600,
    ),
    "VIDEO_NOT_FOUND": Message(
        "No video exists at this link",
        "Check the link for a missing or extra character.",
        "لا يوجد فيديو على هذا الرابط",
        "تأكد من عدم وجود حرف ناقص أو زائد في الرابط.",
        http=404,
        cache_s=600,
    ),
    "AGE_RESTRICTED": Message(
        "This video is age-restricted",
        "YouTube shows it only to signed-in adults. We don't sign in on anyone's behalf.",
        "هذا الفيديو مقيّد بالعمر",
        "يعرضه يوتيوب للبالغين المسجلين فقط، ونحن لا نسجّل الدخول نيابة عن أحد.",
        cache_s=3600,
    ),
    "MEMBERS_ONLY": Message(
        "This video is for channel members or buyers",
        "It is behind a paywall, so we can't read it.",
        "هذا الفيديو لأعضاء القناة أو المشترين",
        "الفيديو خلف اشتراك مدفوع، لذلك لا يمكننا قراءته.",
        cache_s=3600,
    ),
    "VIDEO_UNAVAILABLE": Message(
        "YouTube won't play this video here",
        "It may be blocked in this country or disabled by its owner.",
        "لا يشغّل يوتيوب هذا الفيديو هنا",
        "قد يكون محجوبًا في هذا البلد أو أوقفه صاحبه.",
        cache_s=600,
    ),
    "LIVE_NOT_ENDED": Message(
        "This stream hasn't finished yet",
        "Try again once the live stream has ended and the recording is available.",
        "لم ينتهِ هذا البث بعد",
        "حاول مرة أخرى بعد انتهاء البث وتوفر التسجيل.",
        cache_s=60,
    ),
    "NO_SPEECH": Message(
        "We found no speech in this video",
        "Nobody seems to be talking, so we did not write a summary. Guessing one from the "
        "title would be inventing it. If this is a song, its words can be read only from captions.",
        "لم نجد كلامًا في هذا الفيديو",
        "يبدو أن لا أحد يتكلم فيه، لذلك لم نكتب ملخصًا، فتخمينه من العنوان اختلاق. "
        "وإن كان أغنية، فلا نقرأ كلماتها إلا من النص المرفق بالفيديو.",
        cache_s=3600,  # a song's captions may be refused now and readable later
    ),
    "TOO_LONG": Message(
        "This video is too long for the routes available",
        "No caption route worked and the speech-recognition routes have a length limit. "
        "Adding a hosted speech key raises it.",
        "هذا الفيديو أطول من حد المسارات المتاحة",
        "لم ينجح أي مسار للترجمات النصية، ولمسارات التعرف على الكلام حد أقصى للمدة.",
    ),
    "NO_TRANSCRIPT": Message(
        "We couldn't get a transcript this time",
        "The video looks fine, but every route failed. The list shows why each one did.",
        "تعذّر الحصول على النص هذه المرة",
        "الفيديو سليم لكن كل المسارات فشلت. توضح القائمة سبب فشل كل منها.",
        http=503,
    ),
    "YOUTUBE_UNREACHABLE": Message(
        "YouTube didn't answer",
        "Check the server's internet connection, then try again.",
        "لم يستجب يوتيوب",
        "تحقق من اتصال الخادم بالإنترنت ثم حاول مرة أخرى.",
        http=503,
    ),
    "CANCELLED": Message(
        "Stopped",
        "You stopped this run. Nothing was saved.",
        "تم الإيقاف",
        "أوقفت هذه العملية ولم يُحفظ شيء.",
        http=409,
    ),
    "INTERNAL": Message(
        "Something broke on our side",
        "The error was logged. Trying again is safe.",
        "حدث خطأ لدينا",
        "تم تسجيل الخطأ، ويمكنك المحاولة مرة أخرى بأمان.",
        http=500,
    ),
}


class ZubdaError(Exception):
    code = "INTERNAL"


class VideoError(ZubdaError):
    """The run must stop: this video cannot be processed."""

    def __init__(self, code: str, detail: str = ""):
        if code not in VIDEO_ERRORS:
            raise ValueError(f"unknown video error {code}")
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail

    @property
    def message(self) -> Message:
        return VIDEO_ERRORS[self.code]

    def to_dict(self) -> dict:
        m = self.message
        return {
            "code": self.code,
            "detail": self.detail,
            "title": {"en": m.title_en, "ar": m.title_ar},
            "help": {"en": m.help_en, "ar": m.help_ar},
        }


#: Why a route failed. The router's behaviour depends on these, so they are a closed set.
SOURCE_CODES = {
    "NO_CAPTIONS",  # the video simply has none: not a fault, other caption routes won't help
    "BLOCKED",  # YouTube refused this server (429 / bot check): same endpoint won't help either
    "AUTH",  # missing, wrong or expired key
    "QUOTA",  # rate limit or credits used up
    "TIMEOUT",
    "UPSTREAM",  # 5xx or an answer we can't parse
    "UNSUPPORTED",  # this route can't do this video (language, length...)
    "REJECTED",  # it answered, but the transcript failed the quality gate
}


class SourceError(ZubdaError):
    """One route failed; the next one may still work."""

    def __init__(
        self,
        code: str,
        detail: str = "",
        retry_after: float | None = None,
        domain: str | None = None,
    ):
        if code not in SOURCE_CODES:
            raise ValueError(f"unknown source error {code}")
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail
        self.retry_after = retry_after
        #: Set when the fault lies with something the route depends on, not the route itself.
        self.domain = domain


class LLMError(ZubdaError):
    """A language-model call failed; the next engine may still work."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail
