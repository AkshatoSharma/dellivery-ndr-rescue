"""Words and patterns the rules look for, in English, Hinglish, Hindi and Tamil."""
import re
import unicodedata

DEVA, TAMIL = "\u0900-\u097f", "\u0b80-\u0bff"
DIGITS = {ord(c): str(i % 10) for i, c in enumerate("०१२३४५६७८९௦௧௨௩௪௫௬௭௮௯")}


def clean(text: str) -> str:
    """Lower case, ASCII digits, one spelling for Hindi letters that have a dot below."""
    text = unicodedata.normalize("NFC", text.translate(DIGITS)).replace("\u093c", "")
    text = re.sub("[\u200b-\u200d\ufeff]", "", text).replace("’", "'").replace("‘", "'")
    return re.sub(r"\s+", " ", text).strip().lower()


def rx(*words: str) -> re.Pattern:
    """Whole-word matcher for all four languages. A trailing ~ allows any ending.

    Python's \\b breaks on Hindi and Tamil vowel signs, so boundaries are explicit.
    Tamil adds suffixes to words, so its words are only anchored at the start.
    """
    parts = []
    for w in words:
        open_end, w = w.endswith("~"), clean(w.rstrip("~"))
        assert "~" not in w, f"~ only works at the end: {w}"
        if re.search(f"[{TAMIL}]", w):
            parts.append(f"(?<![{TAMIL}])(?:{w})")
        else:
            letters = DEVA if re.search(f"[{DEVA}]", w) else "a-z0-9"
            parts.append(f"(?<![{letters}])(?:{w})" + ("" if open_end else f"(?![{letters}])"))
    return re.compile("|".join(parts))



OPT_OUT = rx(
    r"unsubscribe", r"opt[ -]?out", r"no more (?:messages|msgs|texts)",
    r"stop (?:sending|messaging|msgi?n?g?|texting|contacting|calling|whatsapping|messages|msgs|"
    r"(?:these|this|the|your|all) (?:messages?|msgs?|texts?|spam))",
    r"(?:don't|dont|do not|never) (?:message|msg|text|contact|whatsapp)(?: me)?",
    r"(?:don't|dont|do not) send (?:me )?(?:any |more |any more )?(?:messages?|msgs?|texts?)",
    r"(?:don't|dont|do not) want (?:these|your|any|more|any more) (?:messages|msgs|texts)",
    r"band kar\w*(?: do| dijiye)? (?:ye |yeh |apne |aapke |sab |sare )*(?:message|msg|sms)s?", r"बंद कर[^ ]* (?:ये |यह |अपने )*(?:मैसेज|मेसेज|संदेश)",
    r"take me off (?:your|the|this) (?:\w+ )?list", r"(?:don't|dont|do not|never) (?:want to |wanna )?hear from (?:you|this number)(?: again)?",
    r"remove (?:me|my number)", r"stop bhej~", r"(?:message|msg|sms)s? (?:bhejna |karna )?(?:band|bandh)",
    r"(?:message|msg|sms)s? (?:mat|na) (?:bhej|kar)~", r"(?:bhejna|bhejne) (?:band|bandh)",
    r"(?:मैसेज|मेसेज|संदेश)[^.।!?]{0,15}(?:बंद|मत|न भेज)~", r"भेजना बंद",
    r"(?:மெசேஜ்|செய்தி|மேசேஜ்)[^.!?]{0,25}(?:நிறுத்து|அனுப்பாதீர்|அனுப்ப வேண்டாம்|வேண்டாம்)",
    r"(?:mat|na) bhej\w* (?:message|msg|sms)", r"(?:message|msg|sms)s? (?:nahin?|nhi) chah~",
    r"(?:मैसेज|मेसेज|संदेश) (?:नहीं|नही) चाहिए", r"message (?:anupp?atheenga|vendam|venam)")
STOP_ALONE = re.compile(r"(?:please |pls |ok |just |कृपया )?(?:stop|स्टॉप|ஸ்டாப்)(?: stop| it| please| pls| now| करो| कीजिए| स्टॉप| ஸ்டாப்)*")   # not "bus stop"

ABUSE = rx(
    "idiots?", "useless", "stupid", "bloody", "fools?", "worst", "go to hell", "shit~", "fuck~",
    "bastards?", "bitch", "assholes?", "rubbish", "pathetic", "shut up", "nonsense", "morons?",
    "wasting my time", "leave me alone", r"(?:don't|dont|stop) (?:disturb|bother|irritat|harass)~",
    "bekaa?r", "bakwaa?s", "pagal", "dimaa?g (?:mat|na) kha~", "dimaa?g kharab", "chutiy~", "madarch~", "b[eh]+nch~",
    "haraa?mi", "kutt[ae]", "kamin[ae]", "saal[ae]", "gadh[ae]", "nikamm[ae]", "ghatiya", "bhaa?g (?:ja|yahan|jao)~",
    r"pareshaa?n (?:mat|na)~", "बेकार", "बकवास", "पागल", "दिमाग मत", "दिमाग न खा~", "परेशान (?:मत|न)",
    "चूतिय~", "हरामी", "कुत्त~", "कमीन~", "साले", "गध~", "निकम्म~", "घटिया",
    "பயனற்ற", "தொல்லை", "முட்டாள்", "மோசமான", "கேவலமான", "லூசு", "நாயே", "போடா")

DISCOUNT = rx(
    "discounts?", r"\d+ ?(?:%|percent|rs|rupees) ?(?:off|kam)", "refunds?", "cash ?back", "coupon",
    "money back", "compensation", "free delivery", "chh?oo?t", "paise (?:wapas|wapis)", "daam kam",
    "छूट", "डिस्काउंट", "रिफंड", "पैसे वापस", "दाम कम", "தள்ளுபடி", "டிஸ்கவுண்ட்", "ரீஃபண்ட்",
    "ரீபண்ட்", "பணத்தை திரும்ப", "thallupadi")

PREPAID = rx(
    "online", "upi", "g ?pay", "google pay", "phone ?pe", "paytm", "net ?banking", "prepaid",
    "(?:payment|pay) link", "link (?:bhej|send|do)~", "send (?:me )?(?:the |a )?link",
    r"(?:credit|debit) card", "by card", "ऑनलाइन", "यूपीआई", "लिंक", "गूगल पे", "फोन पे", "पेटीएम",
    "ஆன்லைன", "யுபிஐ", "லிங்க்", "ஜிபே", "கூகுள் பே")
ALREADY_PAID = rx("already paid", "i (?:have )?paid", "payment (?:is )?done",
                  "(?:pay|payment) (?:kar diya|ho gaya|ho gayi)", "भुगतान (?:कर दिया|हो गया)",
                  "பணம் செலுத்திவிட்டேன்")

NOT_CANCEL = rx(
    r"(?:don't|dont|do not|never) (?:cancel|return)(?: it)?", "cancel (?:mat|na)(?: kar[a-z]*)?", "cancel nahi~",
    "(?:send|bring) it back to (?:me|us)", r"cancel (?:the |that |this |my )?(?:\w+ ){0,2}(?:slot|time|timing|plan)(?: idea)?",
    "wapas mat~", "(?:रद्द|कैंसल|कैंसिल) (?:मत|न)", "वापस मत", "ரத்து செய்யாதீர்கள்", "ரத்து செய்ய வேண்டாம்")
REFUSE_STRONG = rx(
    "cancel~", "never ordered", r"(?:did not|didn't|didnt|not|haven't) order(?:ed)?", "not mine",
    "wrong (?:person|number)", "return (?:it|the|this|kar)~", "(?:take|send) it back",
    "waa?p[ai]s (?:le|kar|bhej)~", r"order (?:hi )?(?:nahin?|nhi|nai) ki~",
    r"(?:nahin?|nhi) (?:mang|manga|mangwa)~", "रद्द", "कैंसल", "कैंसिल", "वापस (?:ले|कर|भेज)~",
    r"(?:ऑर्डर|आर्डर) (?:ही )?नहीं (?:किया|दिया)", "नहीं (?:मंग|मँग)~", "ரத்து", "கேன்சல்", "திருப்பி",
    "ஆர்டர் செய்யவில்லை", "ஆர்டர் பண்ணல", "order pannala")
REFUSE_WEAK = rx(
    r"(?:don't|dont|do not|no longer) (?:want|need)", "not interested", "not needed", "not required", "(?:zaroo?rat|zarurat) nahin?",
    r"(?:nahin?|nhi|nai) (?:chah?iye|chahie|lena|lunga|lungi|loonga)", "(?:नहीं|नही) (?:चाहिए|चाहिये|लेना|लूं?गा|लूँगा|लूंगी)",
    "(?:doosr[ie]|dusr[ie]) jagah se (?:le|kharid)~", "kahi?n aur se (?:le|kharid)~", "(?:दूसरी जगह|कहीं और|दुकान) से (?:खरीद|ले)~",
    "வேண்டாம்", "வேணாம்", "தேவையில்லை", "தேவை இல்லை", "vendam", "venam", "venaam")
FAMILY = rx(r"(?:brother|sister|wife|husband|son|daughter|father|mother|mom|dad|bhai|behen|biwi|papa|"
            r"mummy|beta|beti)(?: ne)?(?: \w+)? (?:ordered|did|order kiya|mangaya|mangwaya)",
            "(?:भाई|बहन|पत्नी|पति|बेटे|बेटी|पापा|मम्मी) ने", "தம்பி|அண்ணன்|மனைவி|கணவர்")

_WHOM = r"(?:you(?! up)|your|him|his|her|them|the|that|this)(?! (?:order|parcel|box|deal|time|traffic|road))"
THREAT = rx(  # towards our staff: a person must see it at once
    rf"(?:i will|i'll|ill|i am going to|i'm going to|gonna)(?: come(?: there)?(?: and| to)?| find you and)? (?:beat|kill|hit|hurt|slap|attack|shoot|stab|burn|smash|break)(?: up)? {_WHOM}",
    "(?<!call )(?<!phone )(?<!chakkar )maa?runga", "maa?r (?:dunga|daa?lunga)", "pee?tunga", "jaan se maa?r~", "goli maa?r~",
    "(?:haath|taa?ng|pair) tod~", "thappad", "मारूंगा", "मारूँगा", "मार (?:दूंगा|दूँगा|डालूंगा|डालूँगा)", "पीटूंगा", "पीटूँगा", "जान से मार~", "गोली मार~",
    "அடிப்பேன்", "உதைப்பேன்", "கொன்றுவிடுவேன்", "கொல்லுவேன்", "வெட்டுவேன்")
DISTRESS = rx(  # the customer may be in danger
    "kill(?:ing)? myself", "end(?:ing)? my life", "suicid~", "want to die", "(?:don't|dont|do not) want to live", "hurt(?:ing)? myself",
    "khudkh?ushi", "aatmahatya", "marna chaht~", "mar jana chaht~", "jeena nahin? chaht~", "jaan de dung[ai]", "आत्महत्या", "खुदकुशी",
    "मरना चाहत~", "मर जाना चाहत~", "जीना नहीं चाहत~", "जान दे दूं?गी?", "தற்கொலை", "சாக விரும்ப", "சாகணும்", "வாழ விரும்பவில்லை")
ADULT = rx("sex", "sexy", "nudes?", "naked", "porn", "horny", "boobs?", "sleep with me", "kiss me", "sogi", "chuda~", "lund", "chumma do",
           "सेक्स~", "नंगी", "चुम्मा", "செக்ஸ்", "நிர்வாண")

YES = rx(
    "yes", "yeah", "yep", "yup", "^ya", "y", "ok", "okay", "okey", "correct", "right", "sure", "confirm~",
    "fine", "perfect", "done", "go ahead", "haa?n", "haa", "ha", "ji", "sahi", "the+k", "thik",
    "bilkul", "zaroor", "kar do", "हाँ", "हां", "हा", "जी", "सही", "ठीक", "बिल्कुल", "कर दो", "ஆம", "சரி(?!யி?ல்ல| ?இல்ல)",
    "ஓகே", "aama~", "sari", "seri")
EMOJI_YES, EMOJI_NO = re.compile("[👍✅👌]"), re.compile("[👎❌]")
HEDGE = rx(  # the customer has not decided yet, even if the message also has "ok" or "yes"
    "wait", "hold on", "but", "correct (?:it|this|the)", "(?:sahi|theek|thik) kar~", "maybe", "perhaps", "not sure", "let me", "think", "hmm+", "if", "need to (?:check|ask)",
    "(?:will|to|i'll) (?:check|confirm|ask)", "(?:one|1|a|ek) (?:min|sec)~", "ruk(?:o|iye|na|ja|jao|jaiye)?", "lekin", "magar",
    "shayad", "agar", "soch~", "poo?ch~", "check kar(?:ke|ta|ti|unga|ungi|na)", "रुक~", "लेकिन", "मगर", "शायद", "अगर", "सोच~", "पूछ~",
    "பொறு", "இருங்க", "ஆனால்", "யோசி", "கேட்டு", "ஒரு நிமிட")
POLITE = rx("please", "pls", "sir", "madam", "mam", "bhai", "bhaiya", "it", "it's", "is", "that", "that's", "thats", "this", "all", "hai",
            "he", "h", "very", "good", "great", "main", "mai", "ghar", "home", "pe", "par", "at", "be", "will", "i'll", "rahung[ai]", "hoon", "hun",
            "delivery", "order", "parcel", "plan", "my", "me", "mujhe", "maine", "said", "told", "you", "to", "for", "works", "sounds", "looks", "jaldi",
            "time", "do", "dijiye", "dena", "need to call", "no need", "se", "ko", "ka", "ye", "yeh", "यह", "मुझे", "मैं", "घर", "पर", "को", "எனக்கு", "book", "the", "i", "am", "हैं?", "है", "भाई", "प्लीज", "இது")
NO = rx("no", "nope", "not", "nahin?", "nhi", "nai", "galat", "wrong", "incorrect", "नहीं", "नही", "गलत",
        "இல்லை", "இல்ல", "சரியில்ல", "சரியல்ல", "தவறு", "வேண்டாம்", "illai?", "vendam", "mat", "मत")
NOT_REALLY_NO = rx("no (?:problem|issue|worries)s?", "koi (?:baat|dikkat|problem) nahin?",
                   "कोई (?:बात|दिक्कत) नहीं", "பரவாயில்லை")
THANKS = rx("thanks?~", "thank you", "thx", "shukriya", "dhanyavaa?d", "धन्यवाद", "शुक्रिया", "நன்றி", "nandri")
WANT = rx(
    "want", "need it", "send (?:it|again)", "deliver~", "redeliver~", "come", "chah?iye", "chahie",
    "bhej~", "aa ?jao", "le (?:lunga|lungi|loonga)", "de do", "rakh (?:lo|lunga)", "चाहिए", "भेज~",
    "आ जा~", "ले लूं?गा", "ले लूँगा", "வேண்டும்", "வேணும்", "அனுப்பு", "வாருங்கள்", "வாங்க", "venum", "anupp?u~")
HUMAN = rx("human", "agent", "real person", "customer care", "manager", "supervisor", "(?:talk|speak) (?:to|with) (?:someone|a person|you|staff|your staff|your team)", "phone (?:pe|par|pr) baat~", "call me(?! (?:on|at|before|when|once))",
           "call (?:karo|kijiye|kar do)", "baat kar(?:ni|na|o|wa|a)~", "executive", "representative", "to a person", "फोन कर~", "कॉल कर~", "बात कर~",
           "அழைக்கவும்", "கால் பண்ண", "பேச வேண்டும்")
INFO = rx("who (?:is this|are you)", "what[a-z' ]{0,12} (?:order|parcel|item|product)", "which (?:order|parcel|item|product)", "what (?:order|parcel|item|product|is this)",
          "how much", "kaun ?s[ai] (?:order|parcel|saman)", "kaun ho", "kya order", "kitn[ae] (?:paise|ka|rupa)~",
          "kis(?:ka| cheez ka) (?:order|parcel)", "scam", "fraud", "कौन सा", "कौनसा", "आप कौन", "कौन हो", "कितने",
          "क्या ऑर्डर", "எந்த ஆர்டர்", "எந்த பார்சல்", "யார் நீங்கள்", "நீங்கள் யார்", "எவ்வளவு")
OFF_TOPIC = rx("cricket", "match", "score", "weather", "movie", "news", "ipl", "recommend~", "joke", "mausam",
               "phone (?:batao|bata do|suggest)", "मैच", "मौसम", "क्रिकेट", "மேட்ச்", "வானிலை", "கிரிக்கெட்")
BACK = rx("return", "waa?p[ai]s", "वापस", "திருப்ப", "seller")
ADDRESS_OK = rx("address (?:is |to |on the (?:parcel|box|order) is )?(?:correct|right|fine|same)", "(?:address|pata) (?:toh? |hi |wala |wahi |bilkul )*(?:sahi|theek|thik|same)(?! (?:nahin?|nhi|nai|karo|kar do|karna))",
                "same address", "wahi (?:address|pata)", "(?:use|keep) (?:the |my )?old address", "old address is (?:ok|okay|good)",
                "पता (?:ही |तो |बिल्कुल )*(?:सही|ठीक|वही)(?! (?:नहीं|नही|कर))", "वही पता", "பழைய முகவரி(?:யே)? (?:சரி|போதும்)", "முகவரி சரி")
ADDRESS_WORD = rx("address", "pata(?! nahi)", "पता(?! नहीं)", "முகவரி", "landmark", "pin ?code", "पिन ?कोड", "பின் ?கோடு")
CASH = rx("cash", "cod", "कैश", "नकद", "கேஷ்", "ரொக்க", "பணமாக")
NO_CASH = rx("(?:no|not|without|don't have|dont have) (?:any )?cash", "cash (?:nahin?|nhi|nai)", "(?:कैश|नकद) नहीं", "(?:கேஷ்|பணம்) இல்லை")
PAYMENT = rx("payment", "pay(?:ing)? (?:mode|method|option)", "भुगतान", "पेमेंट", "பேமெண்ட்", "பேமென்ட்", "கட்டண~")
SWITCH = rx("change~", "chang(?:e|ing)", "badal~", "badl~", "switch~", "convert~", "mode", "method", "option", "बदल~", "மாற்ற")
FROM_CASH = rx(r"(?:cash|cod)(?: on delivery| delivery| payment| wala| ko| ka| bhi| mode)* (?:chang|badal|badl|switch|convert)~",
               r"(?:chang(?:e|ing)|switch|convert)(?: my| the| from| this)* (?:cash|cod)", "(?:कैश|नकद)(?: को| भी)* बदल~")
WRONG = rx("galat", "wrong", "incorrect", "incomplete", "new", "naya", "nayi", "different", "another", "doosr[aie]", "dusr[aie]", "update~", "गलत", "नया", "दूसरा", "தவறு~", "தவறான", "புதிய", "வேறு")
NOT_WRONG = rx("(?:not|isn't) (?:wrong|incorrect)", "(?:galat|wrong) nahin?", "गलत नहीं", "nahin? (?:change|badal)~", "(?:change|badal\\w*) (?:nahin?|mat|na)", "(?:don't|dont|do not) change")
AND_PAYMENT = re.compile(r"\s+(?:aur|and|also|plus|और|மேலும்)\s+(?=[^,;\n]*(?:online|upi|payment|cash|cod\b|ऑनलाइन|पेमेंट|भुगतान|कैश|ஆன்லைன்))", re.I)
CHANGE = rx("change~", "badal~", "reschedule~", "बदल~", "மாற்ற")
SKIP = rx("no landmark", "none", "nothing", "landmark (?:nahi|nhi)~", "koi (?:landmark )?nahi", "कोई नहीं", "लैंडमार्क नहीं",
          "எதுவும் இல்லை")
PLACE = rx(  # a landmark sent on its own
    "temple", "mandir", "masjid", "mosque", "church", "gurudwara", "school", "college", "hospital", "clinic", "medical", "pharmacy", "mall",
    "atm", "bank", "market", "bazaa?r", "shop", "store", "dukaa?n", "park", "garden", "ground", "stadium", "station", "metro", "bus stop",
    "bus stand", "chowk", "circle", "petrol pump", "hotel", "restaurant", "dhaba", "bakery", "office", "theatre", "cinema", "gate", "bridge",
    "flyover", "signal", "gym", "lake", "library", "tower", "मंदिर", "मस्जिद", "स्कूल", "कॉलेज", "अस्पताल", "बैंक", "बाजार", "दुकान", "पार्क",
    "स्टेशन", "स्टॉप", "चौक", "मॉल", "एटीएम", "கோயில்", "கோவில்", "பள்ளி", "கல்லூரி", "மருத்துவமனை", "வங்கி", "கடை", "பூங்கா", "நிலையம்", "ஸ்டாப்")
HOUSE_NUMBER = re.compile(  # "flat number is 19 not 9" corrects one number, it is not a new address
    r"(?:(?:no|nahi|sorry|actually|it's|my|mera|the)[ ,]+)*(?:flat|house|door|plot|room|makaa?n|ghar|h|मकान|फ्लैट|घर)(?: ?(?:number|num|no|नंबर))?[ .:]*"
    r"(?:is |hai |= ?)?(?P<new>(?:[a-z]-?)?\d+[a-z]?(?:/\d+)?)(?: (?:hai|है))?(?:[ ,]*(?:not|nahi|नहीं) (?P<old>(?:[a-z]-?)?\d+[a-z]?(?:/\d+)?))?(?: (?:hai|है))?[ .!]*")

HINGLISH = rx(*("hai hain hoon hun ho tha thi nahi nahin nhi haan kal parso parson aaj subah shaam sham dopahar raat "
                "bhej bhejo bhejna bhej do kar karo karna karta kya kyun kaun ka ki ke ko mein mera meri mujhe "
                "maine mere aap tum yeh ye wo woh chahiye chaiye ghar paas wapas galat sahi theek thik abhi baad "
                "phir pehle lunga lungi dena batao bhaiya bhai ji baje toh aur lekin accha ek do band pata "
                "raha gaya aana aao jao wala nahi mat").split())
ENGLISH = rx(*("the it i my please want can you your this will not don't dont at in and for of am was be have what "
               "which who how when where why with would could should now home near but come send deliver "
               "again they we did didn't never give accept works after before").split())
TANGLISH = rx("naalai~", "nalaik~", "kaalai~", "maalai~", "venum", "vendam", "venam", "aama~", "sari", "seri", "enna",
              "panam", "illa", "illai", "anupp?~", "vaanga", "veetu~", "pannunga", "nandri", "mugavari")

DAY_WORDS = [  # longest meaning first: "tomorrow" sits inside "day after tomorrow"
    (rx("day after(?: (?:tomorrow|tmrw|tmr|tom))?", "overmorrow", "pars[oa]+n?", "परसों", "परसो",
        "நாளை ?(?:க்கு )?மறு ?(?:நாள்|தினம்)", "நாளைக்கு மறுநாள்", "நாளன்னைக்கு", "மறுநாள்", "naalai ?marunaal~"), 2),
    (rx("narson?", "tarson?", "नरसों"), 3),
    (rx("next (?:week|month)", "after a week", "agle (?:hafte|mahine)", "अगले (?:हफ्ते|महीने)", "அடுத்த (?:வாரம்|மாதம்)"), 7),
    (rx("tomorrow", "tomorow", "tommorow", "tommorrow", "tmrw", "tmr", "2moro", "tomm?or+ow", "tom(?= (?:morning|mrng|afternoon|evening|eve|evng|night))", "kal", "kl", "कल", "நாளை", "நாளைக்கு",
        "naalai~", "nalaik~"), 1),
    (rx("today", "tonight", "aaj", "आज", "இன்று", "இன்னிக்கு", "இன்னைக்கு", "innaik~"), 0),
]
NUMBER_WORDS = {"ek": 1, "one": 1, "do": 2, "two": 2, "teen": 3, "three": 3, "एक": 1, "दो": 2, "तीन": 3,
                "chaar": 4, "char": 4, "four": 4, "paanch": 5, "panch": 5, "five": 5, "six": 6, "seven": 7, "das": 10, "ten": 10,
                "चार": 4, "पांच": 5, "पाँच": 5, "दस": 10, "ஒரு": 1, "இரண்டு": 2, "ரெண்டு": 2, "மூன்று": 3}
_N = r"(?<![\da-z])(\d{1,2}|" + "|".join(NUMBER_WORDS) + ")"
IN_DAYS = re.compile(
    rf"(?:in|after) {_N} days?|{_N} (?:days? (?:later|after)|din (?:baad|bad|me|mein)|दिन (?:बाद|में)|"
    r"நாட்க(?:ள்|ளில்|ளுக்கு)|நாள் கழித்து)")
IN_WEEKS = re.compile(
    rf"(?:in|after) {_N} weeks?|{_N} (?:weeks? (?:later|after)|hafte? (?:baad|bad|me|mein)|हफ्ते (?:बाद|में)|"
    r"வாரம் கழித்து|வாரங்கள் கழித்து)")
WEEKDAYS = [rx("monday", "somwaa?r", "सोमवार", "திங்கள்", "திங்கட்"), rx("tuesday", "mangalwaa?r", "मंगलवार", "செவ்வாய்"),
            rx("wednesday", "budhwaa?r", "बुधवार", "புதன்"), rx("thursday", "guruwaa?r", "गुरुवार", "வியாழ"),
            rx("friday", "shukra?waa?r", "शुक्रवार", "வெள்ளி"), rx("saturday", "shaniwaa?r", "शनिवार", "சனி"),
            rx("sunday", "ravi[vw]aa?r", "itwaa?r", "रविवार", "इतवार", "ஞாயிறு", "ஞாயிற்று")]
MONTHS = ("jan feb mar apr may jun jul aug sep oct nov dec").split()
MONTH_WORDS = {"दिसंबर": 12, "जनवरी": 1, "டிசம்பர்": 12, "ஜனவரி": 1}
_M = "|".join(MONTHS + list(MONTH_WORDS))
DATE_FORMS = re.compile(
    rf"(?P<d1>\d{{1,2}})(?:st|nd|rd|th)?(?: of)? ?(?P<m1>{_M})[a-z]*|(?P<m2>{'|'.join(MONTHS)})[a-z]* (?P<d2>\d{{1,2}})(?!\d)|"
    r"(?<![\d/-])(?P<d3>\d{1,2})[/-](?P<m3>\d{1,2})(?![\d/-])|"
    r"(?P<d4>\d{1,2}) ?(?:tareekh|tarikh|तारीख|ஆம் தேதி|ம் தேதி|தேதி)|"
    r"(?P<d5>\d{1,2})(?:st|nd|rd|th)(?![a-z]| (?:floor|cross|main|stage|street|phase|block|lane|road))")

DATE_KO = re.compile(r"(?<!\d)(?<!flat )(?<!house )(?<!plot )(?<!no )(\d{1,2}) ?(?:ko|को)(?![a-z])")      # "25 ko"

SLOT_WORDS = [
    (rx("morning", "mornin", "mrng", "mrning", "subah?", "saver[ae]", "forenoon", "first thing", "सुबह", "सवेरे", "காலை", "kaalai~"), "morning"),
    (rx("afternoon", "aftern?oon", "aftrnoon", "noon", "do?u?pah?a?r", "dopehar", "lunch", "दोपहर", "மதிய", "பிற்பகல்", "madhiyam"), "afternoon"),
    (rx("evening", "evng", "evning", "evenin", "eve", "night", "nite", "tonight", "shaa?m", "raat", "शाम", "रात", "மாலை", "இரவு", "சாயங்கால", "maalai~"), "evening"),
]
NOT_THAT_SLOT = re.compile("(?:" + "|".join(p.pattern for p, _ in SLOT_WORDS) + r")(?: ko)? (?:nahin?|nhi|nai|mat|not|no|नहीं|नही|வேண்டாம்)")
ANYTIME = rx("any ?time", "whole day", "all day", "kabhi bhi", "कभी भी", "எப்போது வேண்டுமானாலும்", "எப்ப வேணாலும்")
CLOCK = re.compile(r"(?<!\d)(\d{1,2})(?:[:.]\d{2})? ?(am|pm|baje|बजे|o'?clock|மணி)")
TIME_RANGE = re.compile(r"between (\d{1,2}) ?(?:am|pm)? ?(?:and|to|-) ?\d{1,2}|(?<!\d)(\d{1,2}) ?(?:-|to|se) ?\d{1,2} ?(?:am|pm|baje|बजे)")
AT_HOUR = re.compile(r"(?:at|after|before|by|till|until) (1[0-2]|[1-9])(?= *(?:$|[,.!?])| (?:tomorrow|today|kal|aaj|on|please|pls)(?![a-z]))")      # "Saturday before 11"
BEFORE_NOON = re.compile(r"before (?:noon|lunch)|(?:dopahar|दोपहर) (?:se|से) (?:pehle|पहले)")
GREETING = re.compile(r"good (?:morning|afternoon|evening|night)")

CLAUSE_END = re.compile(r"[,.;!?।\n]| but | lekin | magar | instead | rather | लेकिन | मगर | ஆனால் ")
NEG_AFTER = rx("nahin?", "nhi", "nai", "mat", "not", "no", "busy", "won't", "can't", "cannot", "impossible", "mushkil",
               "tha", "thi", "aaya", "gaya", "नहीं", "नही", "मत", "था", "थी", "आया", "व्यस्त", "வேண்டாம்", "இல்லை",
               "முடியாது", "இருக்க மாட்டேன்", "vendam")
NEG_BEFORE = rx("not", "won't", "can't", "cannot", "don't", "dont", "busy", "except", "no")
EITHER = rx("or", "ya", "या", "அல்லது")

PIN_CUE = r"(?:pin ?code|pin|postal code|zip(?: ?code)?|पिन ?कोड|पिन|பின் ?கோடு|பின்கோட்)"
PIN_LABELLED = re.compile(rf"{PIN_CUE}[^\d]{{0,20}}(\d[\d ]{{1,9}}\d)")
PIN_BARE = re.compile(r"(?<![\d-])(\d{6}|\d{3} \d{3})(?![\d])")
PIN_EITHER = re.compile(r"(?<!\d)\d{3} ?\d{3} ?(?:or|ya|/|या|அல்லது) ?\d{3} ?\d{3}(?!\d)", re.I)
PIN_NOT = re.compile(r"(?<![a-z])not \d{6}(?!\d)|(?<!\d)\d{6} (?:nahin?|nhi|नहीं|नही)(?![a-z])", re.I)      # "400021 not 411021"
PIN_LAST = re.compile(r"(?<![\d-])(\d{5}|\d{7})(?=[^\d]*$)")
ADDRESS_CUE = rx(
    "flat", "house", "plot", "door", "h ?no", "room", "building", "bldg", "apartments?", "apt", "sector", "street", "st",
    "road", "rd", "nagar", "colony", "lane", "cross", "floor", "block", "society", "tower", "phase", "landmark", "near",
    "opposite", "opp", "behind", "ke pa+s", "ke saa?mne", "makaa?n", "gali", "मकान", "घर नंबर", "गली", "के पास", "के सामने",
    "फ्लैट", "प्लॉट", "அருகில்", "பக்கத்தில்", "எதிரில்", "வீட்டு எண்", "தெரு", "சாலை")
LAND_BEFORE = re.compile(
    r"^(?P<kind>nearby|near|landmark|opposite|opp|behind|beside|next to|in front of|close to|लैंडमार्क|லேண்ட்மார்க்)"
    r"(?: is| hai| to)?[ :.-]*(?P<name>.+)$", re.I)
LAND_AFTER = re.compile(
    r"^(?P<name>.+?) (?P<kind>ke paa?s|ke saa?mne|ke pee?che|ke bagal(?: mein)?|के पास|के सामने|के पीछे|के बगल में|"
    r"அருகில்|அருகே|பக்கத்தில்|எதிரில்|பின்னால்)(?: hai| mein| है)?$", re.I)
LEAD = re.compile(
    r"^(?:(?:sorry|actually|yes|no|haan|nahi|ok|hi|hello|please|update|it is|it's|its|that is|i live (?:at|in)|i stay (?:at|in)|"
    r"my|mera|the|new|naya|full|complete|pura|poora|correct|right|sahi|address|pata|to|is|hai|ye|yeh|yahan|deliver|send|at|"
    r"सही|नया|पूरा|मेरा|पता|है|यह|சரியான|புதிய|என்|முகவரி|முழு)[ :=-]+)+", re.I)
TAIL = re.compile(r"(?:\s+(?:hai|h|है|please|pls|ok|only))+$", re.I)
JUNK = rx(
    "wrong", "galat", "missing", "incomplete", "incorrect", "गलत", "அ?தவறு", "sorry", "deliver~", "send", "call me", "bhej~", "please",
    "update", "change~", "thanks?", "hai", "tha", "है", "था", "i", "you", "mein", "kal", "tomorrow", "today", "मे", "भेज~",
    "மன்னிக்கவும்", "அனுப்பு", "yes", "haan", "no", "nahi", "address", "the", "it", "phone", "mobile", "number", "பின்கோடு", "माफ~", "ஆம்", "is")

# A time written next to an address: "tomorrow evening to Flat 3". Weekdays need a slot or "ko": "Sunday Market Road" is a place.
_SOON = r"(?:day after tomorrow|tomorrow|tomorow|tmrw|today|kal|parso|aaj|कल|परसों|आज|நாளை மறுநாள்|நாளை|இன்று)"
_WEEKDAY = r"(?:(?:mon|tues|wednes|thurs|fri|satur|sun)day|(?:som|mangal|budh|guru|shukr|shani|ravi)waa?r|(?:सोम|मंगल|बुध|गुरु|शुक्र|शनि|रवि)वार|"
_WEEKDAY += r"(?:திங்கள்|திங்கட்|செவ்வாய்|புதன்|வியாழன்|வெள்ளி|சனி|ஞாயிறு|ஞாயிற்று)(?:க்? ?கிழமை)?)"
_PART = r"(?:morning|afternoon|evening|night|subah|dopahar|shaa?m|raat|सुबह|दोपहर|शाम|காலை|மதியம்|மாலை)"
_LINK = r"(?:ko|to|at|in the|mein|tak|को)"
_TIME = rf"(?:{_SOON}(?: {_LINK})? {_PART}(?: {_LINK})?|{_SOON}(?: {_LINK}|(?= \d| (?:flat|house|h no|plot|room|door|shop)\b|$))|{_WEEKDAY}(?: {_LINK})? {_PART}(?: {_LINK})?|(?:{_WEEKDAY}|{_PART}) {_LINK})"
TIME_FIRST = re.compile(rf"^(?:(?:on|by) )?{_TIME}(?= |$)", re.I)
TIME_LAST = re.compile(rf"(?: (?:pe|par|on|by))? (?:{_SOON}(?: {_LINK})?(?: {_PART})?|{_WEEKDAY}(?: {_LINK})? {_PART})(?: {_LINK})?$", re.I)
TIME_FILLER = rx("ko", "to", "at", "on", "in", "the", "after", "before", "by", "around", "between", "and", "se", "ke", "baad", "pehle", "tak",
                 "come", "aana", "aao", "do", "dena", "pe", "par", "को", "के", "बाद", "पहले")

CITY_NAMES = {"मुंबई": "Mumbai", "दिल्ली": "Delhi", "पुणे": "Pune", "लखनऊ": "Lucknow", "पटना": "Patna", "जयपुर": "Jaipur",
              "சென்னை": "Chennai", "கோயம்புத்தூர்": "Coimbatore", "கோவை": "Coimbatore"}
CITIES = ("Mumbai", "Delhi", "Bengaluru", "Bangalore", "Pune", "Hyderabad", "Chennai", "Coimbatore", "Lucknow", "Patna", "Jaipur",
          "Gurugram", "Gurgaon", "Noida", "Greater Noida", "Ghaziabad", "Faridabad", "Kolkata", "Howrah", "Ahmedabad", "Surat", "Vadodara", "Rajkot",
          "Nagpur", "Nashik", "Thane", "Navi Mumbai", "Indore", "Bhopal", "Raipur", "Kochi", "Thiruvananthapuram", "Kozhikode", "Visakhapatnam",
          "Vijayawada", "Chandigarh", "Ludhiana", "Amritsar", "Kanpur", "Agra", "Varanasi", "Prayagraj", "Dehradun", "Ranchi", "Guwahati",
          "Bhubaneswar", "Madurai", "Tiruchirappalli", "Mysuru", "Mangaluru", "Jodhpur", "Udaipur")
_PHONE_LABEL = r"(?:phone|mobile|contact|whatsapp|number|no|नंबर|फोन|मोबाइल|நம்பர்|எண்|போன்|மொபைல்)"
PHONE = re.compile(rf"(?:(?:my|mera|meri|मेरा|என்) )?(?:{_PHONE_LABEL}[ .:-]*){{0,3}}(?:(?:is|hai|है) )?(?<!\d)(?:\+?91[ -]?)?[6-9]\d{{9}}(?!\d)", re.I)
CLEAR = [re.compile(f"(?:{p.pattern})[a-z'{DEVA}{TAMIL}]*") for p in (  # the only words allowed in a clear yes
    REFUSE_STRONG, REFUSE_WEAK, YES, THANKS, WANT, POLITE, BACK, CASH, CLOCK, DATE_FORMS, *(p for p, _ in DAY_WORDS + SLOT_WORDS), *WEEKDAYS)]
