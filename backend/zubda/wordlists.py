"""Small word lists used to rank sentences, spot filler, and compare numbers."""

STOP_WORDS = """
a an and are as at be been but by can could did do does for from get go going had has have
he her him his how i if in into is it its just know like me more my no not now of on one or
our out so some than that the their them then there these they this to too up us was we well
were what when where which who will with would you your because about very really think say
said thing things all any also here those okay ok right yeah yes even much something someone
anything lot kind only actually basically let see
في من على إلى عن مع هذا هذه ذلك تلك التي الذي الذين اللي أن إن أنا أنت هو هي نحن هم كان كانت
يكون لا ما لم لن قد كل بعض أو ثم و يا لكن بس يعني لما إذا حتى بعد قبل عند عشان كده ده دي إحنا
انا انت مش هنا هناك أي كيف ليش شو وش ايش أيضا جدا بين غير فيه فيها عليه منه له
اه آه طيب طبعا تمام خلاص والله نعم ايوه مثلا شيء حاجة اني انه انها انهم كنت كنا اكون ليه ايه
إزاي ولا لو مو ما وما ولكن فقط كذا كذلك هذي هاي هذيك عندي عندك عنده الى اذا قاعد جالس نفس
"""

#: Sounds people make while thinking, by language: "um" is a real word in Portuguese.
FILLERS = {
    "en": "uh uhh um umm uhm er erm hmm mm",
    "ar": "امم اممم أمم إمم ممم",
}

#: Words a sentence can open with that only make sense after the sentence before it.
OPENERS = {
    "en": "so and but now well okay ok right yeah then because or also",
    "ar": "طيب بس لكن ولكن يعني والله نعم إذا اذن وبعدين ثم",
}

#: Opening with one of these points at something said earlier.
POINTING = """
that that's this it it's he he's she she's they they're these those which there there's
هذا وهذا فهذا هذه وهذه فهذه هو وهو فهو هي وهي فهي ذلك فذلك وبذلك تلك وتلك هم وهم فيها عليه كذلك
وليست وليس بل كما
"""

#: A sentence that opens with one of these is the tail of the one before it: "which ends with",
#: "and that because".
TAILS = """
which whose whom
التي والتي الذي والذي الذين والذين واللي مما حيث وذلك
"""

#: Where a long unpunctuated run can be cut without splitting a thought.
JOINERS = """
and but so because then when while which if or
لكن ولكن بس لأن لأنه لأني عشان علشان ثم وبعدين بعدين لما ولما فلما وكان وكنت حتى إذا ولو يعني
"""

#: Speakers announce what matters. After Edmundson's "cue words" (1969).
SIGNALS = """
important key main reason problem answer solution lesson result means finally learned learn idea
because goal purpose message secret mistake best worst
أهم مهم المهم سبب السبب المشكلة مشكلة الحل حل درس الدرس نتيجة النتيجة فكرة الفكرة رسالة الرسالة
الخلاصة تعلمت لأن هدف الهدف
"""

#: A sentence with one of these greets, introduces a guest or asks for something.
GREETINGS = """
subscribe sponsor hello welcome
اشتركوا مرحبا أهلا نرحب ضيفنا ضيفتنا مشاهدينا
"""

#: The same, but only in a short sentence: "thanks to this discovery..." can matter.
CHATTER = """
channel thanks thank guest
القناة شكرا
"""

#: Words that always say "not", to notice when a translation has lost one. Left out: words with a
#: second meaning, such as "ما" (what), "ألم" (pain) and "فلم" (film).
NOT = {
    "en": "not no never none nobody nothing nor neither cannot without",
    "ar": "لا فلا ألا لم ولم لن ولن فلن ليس وليس فليس أليس ليست وليست ليسوا لست لسنا لستم مش ومش",
}
#: What a translation may use instead.
OTHER_NOT = {
    "en": r"""
nowhere only except unless hardly rarely fail\w* lack\w* abnormal\w* unnatural\w* impossible unable
unknown unlikely unaware unclear unnecessary unwilling untrue wrong
""",
    "ar": "دون بدون بلا غير بغير لغير عدم بعدم لعدم سوى لولا",
}

#: Position in the list is the value: zero, one, two...
UNITS = (
    """zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen
    fifteen sixteen seventeen eighteen nineteen""",
    "صفر واحد اثنان ثلاثة أربعة خمسة ستة سبعة ثمانية تسعة عشرة",
    "صفر واحدة اثنين ثلاث أربع خمس ست سبع ثماني تسع عشر",
)
#: Twenty, thirty... ninety.
TENS = (
    "twenty thirty forty fifty sixty seventy eighty ninety",
    "عشرون ثلاثون أربعون خمسون ستون سبعون ثمانون تسعون",
    "عشرين ثلاثين أربعين خمسين ستين سبعين ثمانين تسعين",
)
BIG = {
    "hundred": "100",
    "مئة": "100",
    "مائة": "100",
    "thousand": "1000",
    "ألف": "1000",
    "million": "1000000",
    "مليون": "1000000",
    "half": "50",
    "نصف": "50",
    "both": "2",
    "twice": "2",
}
