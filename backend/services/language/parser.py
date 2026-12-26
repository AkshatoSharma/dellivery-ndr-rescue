"""Turn one customer message into signals. Rules only; it never decides anything."""
import re
import unicodedata
from dataclasses import dataclass
from datetime import date, timedelta

from backend.services.language.vocabulary import *  # noqa: F403


def _mentions(text: str, table) -> list:
    """[(start, end, value)] in reading order, longest phrase first, negated ones dropped."""
    found, masked = [], text
    for pattern, value in table:
        for m in pattern.finditer(masked):
            found.append((m.start(), m.end(), value))
        masked = pattern.sub(lambda m: "\x00" * len(m.group()), masked)
    found.sort()
    kept = []
    for i, (start, end, value) in enumerate(found):
        after = text[end:found[i + 1][0]] if i + 1 < len(found) else text[end:]
        before = text[found[i - 1][1]:start] if i else text[:start]
        after = CLAUSE_END.split(after)[0]
        before = CLAUSE_END.split(before)[-1]
        if not NEG_AFTER.search(after) and not NEG_BEFORE.search(before):
            kept.append((start, end, value))
    return kept


def _pick(text: str, mentions: list):
    """One value, or None if the customer left it open ("kal ya parso"). Later wins."""
    values = [v for _, _, v in mentions]
    if len(set(values)) > 1 and EITHER.search(text[mentions[0][1]:mentions[-1][0]]):
        return None
    return values[-1] if values else None


def _next_date(day: int, month: int, today: date) -> date | None:
    """The nearest coming date with this day number (month 0 = any month)."""
    coming = (today + timedelta(days=n) for n in range(62))
    return next((d for d in coming if d.day == day and month in (0, d.month)), None)


def find_day(text: str, today: date) -> date | None:
    for pattern, size in ((IN_DAYS, 1), (IN_WEEKS, 7)):
        m = pattern.search(text)
        if m:
            n = m.group(1) or m.group(2)
            return today + timedelta(days=size * (int(n) if n.isdigit() else NUMBER_WORDS[n]))
    for m in DATE_FORMS.finditer(text):
        g = m.groupdict()
        day = int(next(g[k] for k in ("d1", "d2", "d3", "d4", "d5") if g[k]))
        mon = g["m1"] or g["m2"]
        month = (MONTH_WORDS.get(mon) or MONTHS.index(mon) + 1) if mon else int(g["m3"] or 0)
        found = _next_date(day, month, today)
        if found:
            return found
    near, named = _mentions(text, DAY_WORDS), _mentions(text, [(p, i) for i, p in enumerate(WEEKDAYS)])
    if near and named:                                    # "tomorrow or saturday": ask which one
        first, second = sorted((near[-1], named[-1]))
        if EITHER.search(text[first[1]:second[0]]):
            return None
    day = _pick(text, near)
    if day is not None:
        return today + timedelta(days=day)
    week = _pick(text, named)
    if week is not None:
        return today + timedelta(days=(week - today.weekday()) % 7)
    m = DATE_KO.search(text)
    return _next_date(int(m.group(1)), 0, today) if m else None


def find_slot(text: str) -> str | None:
    text = BEFORE_NOON.sub("morning", GREETING.sub(" ", text))
    slot = _pick(text, _mentions(text, SLOT_WORDS))
    if slot:
        return slot
    span = TIME_RANGE.search(text)
    if span:                                              # "between 2 and 4": the start decides
        hour = int(span.group(1) or span.group(2))
        return "afternoon" if hour in (12, 1, 2, 3) else "evening" if hour < 8 else "morning"
    m = CLOCK.search(text)
    if m:
        hour, unit = int(m.group(1)), m.group(2)
        if unit == "am":
            return "morning"
        if hour == 12 or hour <= 3:
            return "morning" if re.search(r"(?:before|till|by) $", text[:m.start()]) else "afternoon"
        if unit == "pm" or hour < 8:
            return "evening"
        return "morning"
    m = AT_HOUR.search(text)
    if m:
        hour = int(m.group(1))
        return "afternoon" if hour in (12, 1, 2, 3) else "evening" if hour < 8 else "morning"
    return "morning" if ANYTIME.search(text) else None


def find_pincode(text: str, expecting: bool) -> str | None:
    """Digits the customer means as a pincode. May have the wrong length: caller checks."""
    text = PIN_NOT.sub(" ", PHONE.sub(" ", text))
    bare, labelled = PIN_BARE.findall(text), PIN_LABELLED.search(text)
    if len(set(bare)) > 1 and PIN_EITHER.search(text):
        return None                                       # "400021 or 411021": ask which one
    if bare:
        return bare[-1].replace(" ", "")
    if labelled:
        return labelled.group(1).replace(" ", "")
    last = PIN_LAST.search(text)
    if last and (expecting or ADDRESS_CUE.search(text)):
        return last.group(1)
    if expecting:
        only = re.fullmatch(r"\D*(\d{3,9})\D*", text)
        return only.group(1) if only else None
    return None


def _only_time(text: str) -> bool:
    """True for a piece like "26 dec 5 baje ke baad", which is not part of an address."""
    if not (CLOCK.search(text) or DATE_FORMS.search(text) or TIME_RANGE.search(text)):
        return False
    for pattern in (TIME_RANGE, CLOCK, DATE_FORMS, *(p for p, _ in SLOT_WORDS + DAY_WORDS), JUNK, TIME_FILLER):
        text = pattern.sub(" ", text)
    return not re.search(r"\w", text)


def find_address(raw: str, pin: str | None, cities: tuple) -> tuple:
    """(line1, landmark, city) from free text, original spelling kept."""
    text = PIN_NOT.sub(" ", unicodedata.normalize("NFC", raw.translate(DIGITS)))
    if pin:
        spaced = " ?".join(pin)
        text = re.sub(rf"(?:{PIN_CUE}[^\d,]{{0,20}})?(?<!\d){spaced}(?!\d)(?: ?(?:hai|है))?", ", ", text, flags=re.I)
    text = AND_PAYMENT.sub(", ", PIN_EITHER.sub(", ", text))
    text = PHONE.sub(" ", text)
    text = re.sub(r"\b(no|h|st|rd|opp|apt|dr|flr|bldg)\.", r"\1 ", text, flags=re.I)
    text = re.sub(r"\s+(?=(?:near|opposite|opp|behind|landmark|next to|in front of|beside|close to)\b)", ", ", text, flags=re.I)
    lines, landmark, city = [], None, None
    for seg in re.split(r"[,.;:!?।\n]+", text):
        seg = TAIL.sub("", LEAD.sub("", re.sub(r"\s+", " ", seg).strip(" -"))).strip(" -")
        seg = LEAD.sub("", TIME_LAST.sub("", TIME_FIRST.sub("", seg)).strip(" -"))
        if not seg or _only_time(clean(seg)):
            continue
        about_money = PREPAID.search(clean(seg)) or PAYMENT.search(clean(seg)) or CASH.search(clean(seg))
        if about_money and not re.search(r"\d", seg) and not ADDRESS_CUE.search(clean(seg)):
            continue
        if re.fullmatch("landmark|near|लैंडमार्क", clean(seg)):       # "Landmark: opposite the mall"
            continue
        known = CITY_NAMES.get(clean(seg)) or next((c for c in cities if clean(c) == clean(seg)), None)
        if known:
            city = known
            continue
        m = LAND_BEFORE.match(seg) or LAND_AFTER.match(seg)
        if m:
            name = LEAD.sub("", m.group("name")).strip()
            numbers = list(re.finditer(r"\d+[A-Za-z]?\b", name))
            if m.re is LAND_AFTER and not lines and numbers and name[numbers[-1].end():].strip():
                lines.append(name[:numbers[-1].end()])     # "Flat 3 Sector 21 SBI ATM ke paas"
                name = name[numbers[-1].end():].strip()
            kind = clean(m.group("kind"))
            if re.search("opp|saa?mne|सामने|எதிரில்|front", kind):
                name = "Opposite " + name
            elif re.search("behind|pee?che|पीछे|பின்னால்", kind):
                name = "Behind " + name
            landmark = name
        elif re.search(r"\d", seg) or not JUNK.search(clean(seg)):
            lines.append(seg)
    return ", ".join(lines) or None, landmark, city



@dataclass
class Signals:
    lang: str | None = None          # None = the text does not tell
    opt_out: bool = False
    abuse: bool = False
    discount: bool = False
    prepaid: bool = False
    already_paid: bool = False
    refuse: bool = False
    want: bool = False
    yes: bool = False
    unsure: bool = False             # "ok wait", "is it ok?"
    no: bool = False
    thanks: bool = False
    human: bool = False
    threat: bool = False             # towards our staff
    distress: bool = False           # the customer may be in danger
    adult: bool = False
    info: bool = False
    back: bool = False               # a bare "return"
    conflict: bool = False           # the two readers disagree
    maybe_refuse: bool = False       # only the LLM thinks so: we ask
    maybe_stop: bool = False
    fix_address: bool = False        # wants another address, but has not typed it yet
    address_ok: bool = False
    address_word: bool = False
    skip: bool = False
    cash: bool = False
    change: bool = False
    place: bool = False              # the message names a landmark
    house: tuple | None = None       # (new number, old number or None)
    day: date | None = None
    slot: str | None = None
    pincode: str | None = None
    line1: str | None = None
    landmark: str | None = None
    city: str | None = None

    def trace(self) -> dict:
        """What we understood, for the timeline. Address values are left out on purpose."""
        out = {k: v for k, v in self.__dict__.items() if v not in (None, False)}
        for k in ("line1", "landmark", "pincode", "city", "house"):
            if k in out:
                out[k] = "(given)"
        if self.day:
            out["day"] = self.day.isoformat()
        return out


def detect_language(text: str) -> str | None:
    """One Tamil or Hindi letter decides: customers type addresses in English letters."""
    if re.search(f"[{TAMIL}]", text):
        return "ta"
    if re.search(f"[{DEVA}]", text):
        return "hi"
    if TANGLISH.search(text):
        return "ta"
    hinglish, english = len(HINGLISH.findall(text)), len(ENGLISH.findall(text))
    if hinglish and hinglish >= english:
        return "hinglish"
    return "en" if english else None


def understand(raw: str, today: date, expecting: str | None = None) -> Signals:
    """`expecting` is what the agent just asked for: address, pincode or None."""
    s, text = Signals(), clean(raw)
    s.lang = detect_language(text)
    bare = re.sub(r"[.,!?;:।*\"']", " ", text)
    s.opt_out = bool(STOP_ALONE.fullmatch(re.sub(r"\s+", " ", bare).strip()) or OPT_OUT.search(text)
                     or re.search(r"(?<!BUS )(?<!Bus )(?<!bus )\bSTOP\b(?! (?:wasting|WASTING))", raw)
                     and not re.search(r"\bSTOP (?:THE|MY|THIS)? ?(?:DELIVERY|ORDER|PARCEL)", raw, re.I)
                     and not re.search(r"\b(?:DON'T|DONT) STOP", raw, re.I))
    s.abuse = bool(ABUSE.search(text))
    s.threat, s.distress, s.adult = (bool(p.search(text)) for p in (THREAT, DISTRESS, ADULT))
    s.discount = bool(DISCOUNT.search(text))
    s.already_paid = bool(ALREADY_PAID.search(text))
    s.prepaid = bool(_mentions(text, [(PREPAID, True)])) and not s.already_paid
    switches = FROM_CASH.search(text) or (PAYMENT.search(text) and SWITCH.search(text) and not CASH.search(text))
    if switches and not (s.already_paid or NOT_WRONG.search(text)):
        s.prepaid = True                                  # "change my payment": the only change we offer is to online
    s.thanks, s.human, s.info = (bool(p.search(text)) for p in (THANKS, HUMAN, INFO))
    s.address_ok, s.address_word = bool(ADDRESS_OK.search(text)), bool(ADDRESS_WORD.search(text))
    s.fix_address = bool(s.address_word and not s.address_ok and (SWITCH.search(text) or WRONG.search(text)) and not NOT_WRONG.search(text))
    s.skip = bool(SKIP.search(text)) and not re.search(r"\d", text)
    s.cash = bool(CASH.search(text)) and not NO_CASH.search(text)
    s.change, s.place = bool(CHANGE.search(text)), bool(PLACE.search(text))
    house = HOUSE_NUMBER.fullmatch(text)
    s.house = (house["new"].upper(), (house["old"] or "").upper() or None) if house else None

    # Address first, then remove it, so "Morning Glory Apartments" is not a time slot.
    rest = text
    s.pincode = find_pincode(text, expecting in ("address", "pincode"))
    if s.pincode or (ADDRESS_CUE.search(text) and not s.skip and (expecting == "address" or
                                                  (s.address_word and re.search(r"\d", text)))):
        s.line1, s.landmark, s.city = find_address(raw, s.pincode, CITIES)
        for part in (s.line1, s.landmark):
            for piece in (part or "").split(", "):
                if piece:
                    rest = rest.replace(clean(piece), " , ")
        if s.pincode:
            rest = rest.replace(s.pincode, " , ")

    kept = NOT_CANCEL.search(rest)
    rest_refuse = NOT_CANCEL.sub(" ", rest)
    calm = NOT_REALLY_NO.sub(" ok ", rest)
    when = re.sub(r"^(?:no|nope)(?= )", ",", calm)        # "no saturday evening" corrects us, it does not rule out Saturday
    s.day, s.slot = find_day(when, today), find_slot(when)
    if s.slot and not s.day:                              # "kal shaam nahi, subah" still means kal
        s.day = find_day(NOT_THAT_SLOT.sub(" ", when), today)
    s.back = bool(BACK.search(rest_refuse))
    asks = "?" in text and len(text.split()) > 3
    if s.day and not s.slot and (OFF_TOPIC.search(rest) or (asks and not WANT.search(rest))):
        s.day = None                                      # "What is the cricket score today?"
    s.want = bool(kept or FAMILY.search(rest) or WANT.search(REFUSE_WEAK.sub(" ", rest_refuse)))
    strong = REFUSE_STRONG.search(rest_refuse)
    if kept or (strong and FAMILY.search(rest)):
        strong = None
    # "Don't want it tomorrow, come Saturday" is a new day, not a refusal.
    s.refuse = bool(strong or (REFUSE_WEAK.search(rest_refuse) and not s.day and not s.slot))
    # "Yes, thanks. No need to call" is a yes; "ok, nahi" is not.
    lead = re.match(rf"(?:{YES.pattern})[ ,.!]+(?P<rest>.*)", calm)
    if lead and len(lead["rest"].split()) >= 3 and re.match(r"[^ ]*[,.!]", calm) \
            and not re.search(r"\bbut\b|lekin|wrong|galat|गलत|தவறு", calm):
        calm = "ok"
    s.no = bool(NO.search(calm) or (EMOJI_NO.search(raw) and not EMOJI_YES.search(raw)))
    agrees = bool(YES.search(calm) or EMOJI_YES.search(raw))
    other = calm
    for pattern in CLEAR:
        other = pattern.sub(" ", other)
    extra = re.search(r"[^\W_]", other)                  # any word that does not belong in a clear yes
    s.unsure = bool(HEDGE.search(text) or ((agrees or s.refuse) and (extra or "?" in text)) or (agrees and EMOJI_NO.search(raw)))
    s.yes = agrees and not s.no and not s.unsure
    return s
