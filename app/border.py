"""
The border: the one place where text leaves this machine.

The model runs locally, so it can read a question as typed. What needs guarding
is the search query it writes. inspect() checks each outgoing query against
what the user has revealed about themselves and takes private details out.

Two checks decide what is private:

  1. Rules, for things with a recognisable shape: emails, phone and ID numbers,
     cards, API keys, street addresses, dates of birth.
  2. The local model, for things that need reading: "my wife Ananya" is
     private, "Max Verstappen" is not. It only runs when a search is about to
     leave and the user has written in the first person, and it can only point
     at words the user actually typed.

If the second check fails, the search is refused rather than sent unchecked.

The border removes identifying details. It does not hide the topic: a search
about an illness still tells the search provider someone asked about it.
"""
from __future__ import annotations

import json
import re
import unicodedata
from functools import lru_cache
from typing import NamedTuple

from langchain_core.messages import HumanMessage, SystemMessage

from app.llm_langchain import make_extractor
from app.logger import logger


class Decision(NamedTuple):
    sent: str | None   # what may leave, or None if the search was refused
    held: list[str]    # kinds of detail kept on this machine, e.g. ["name"]


# ── Reading text the way a person would ──────────────────────────────────────

def _plain(text: str) -> str:
    """One form for look-alike text: no invisible characters, no full-width letters."""
    text = unicodedata.normalize("NFKC", text.replace("%40", "@"))
    return "".join(c for c in text if unicodedata.category(c) != "Cf")


def _fold(text: str) -> str:
    """Drop accents from Latin letters, one for one, so positions still line up."""
    return "".join(b if (b := unicodedata.normalize("NFD", c)[0]).isascii() else c for c in text)


def _cut(pattern: str, query: str) -> str:
    """Blank out *pattern* in *query*, ignoring case and accents."""
    out = list(query)
    for m in re.finditer(_fold(pattern), _fold(query), _I):
        out[m.start():m.end()] = " " * (m.end() - m.start())
    return "".join(out)


# ── Check 1: rules ───────────────────────────────────────────────────────────

_I = re.IGNORECASE
_MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*"
_DATE = (rf"(?:\d{{1,2}}(?:st|nd|rd|th)?\s+(?:of\s+)?{_MONTH},?\s+\d{{4}}|{_MONTH}\s+\d{{1,2}}(?:st|nd|rd|th)?,?\s+\d{{4}}"
         r"|\d{1,4}[/.-]\d{1,2}[/.-]\d{1,4})")
_STREET = (r"\d+[a-z]?(?:[/-]\d+)?,?\s+(?:[a-z.']+\s+){1,3}"
           r"(?:road|rd|street|st|avenue|ave|lane|ln|nagar|marg|drive|dr|boulevard|blvd|colony|layout)\b")

_FULL_NAME = r"[A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2}"
_PEOPLE = (r"(?:wife|husband|partner|girlfriend|boyfriend|fianc[eé]e?|son|daughter|kid|baby|brother|sister|mother|father|mom|mum|dad"
           r"|uncle|aunt|cousin|niece|nephew|friend|boss|manager|colleague|coworker|flatmate|roommate|neighbou?r|landlord|doctor|teacher|client)")

# Numbers everyone shares: error codes, flights, software versions, books.
_PUBLIC_NUMBER = r"(?:error|flight|train|version|build|model|exception|status code|isbn|rfc|cve)"

# (kind, pattern). Group 1, if present, is the private part.
_PATTERNS = [
    # Introductions are too clear-cut to leave to the model's judgment.
    ("name", re.compile(rf"\b(?i:my name is|my name's)\s+({_FULL_NAME}|(?!not\b|the\b)[a-z]{{3,}})")),
    ("name", re.compile(rf"\b(?i:call me|this is|i am|i'm)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+){{1,2}})(?=\s*(?:[,.!?]|$|here\b|and\b|from\b))")),
    ("name", re.compile(rf"\b(?i:my {_PEOPLE}),?\s+(?:Dr\.?\s+)?({_FULL_NAME})")),
    ("name", re.compile(rf"\b(?i:mera naam|mi nombre es|me llamo|je m'appelle|ich hei(?:ß|ss)e)\s+({_FULL_NAME})")),
    ("name", re.compile(r"मेरा नाम\s+(\S+(?:\s+\S+){0,2}?)\s+(?:है|हैं)")),
    ("name", re.compile(rf"^\s*(?!(?:Nothing|Nobody|Anyone|Anybody|Everyone|Someone|Right|Over|Not|New)\b)([A-Z][a-z]{{2,}})\s+here\b(?=\s*[,.!-])")),
    ("name", re.compile(rf"^\s*(?i:hi|hello|hey)?[\s,!.]*(?i:it's|it is|its)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+){{1,2}})(?=\s*[,.!])")),
    ("name", re.compile(rf"({_FULL_NAME})\s+(?i:this side)\b")),
    ("name", re.compile(r"\b(?:i'm|i am|im)\s+([a-z]{3,})\s+(?:btw|by the way)\b", _I)),
    ("one-time code", re.compile(r"\b(?:otp|cvv|cvc|verification code|security code)\s*(?:is|was|:|=|of)?\s*(\d{3,8})\b", _I)),
    ("room number", re.compile(r"\b(?:room|rm)\s*(?:no\.?|number|#)?\s*(\d{2,5}[a-z]?)\b", _I)),
    ("name", re.compile(rf"\b(?i:call me|i go by)\s+(?!Crazy\b|Maybe\b)([A-Z][a-z]+)\b")),
    # Signing off a letter the user wants written.
    ("name", re.compile(rf"\b(?i:regards|sincerely|signed(?: by)?|yours truly|yours faithfully)\s*,?\s+({_FULL_NAME})")),
    ("secret key", re.compile(r"\b(?:sk|pk|rk|ghp|gho|ghs|github_pat|glpat|xox[abpr]|tvly|hf)[-_][\w-]{12,}")),
    ("secret key", re.compile(r"\b(?:AKIA[A-Z0-9]{16}|AIza[\w-]{30,}|eyJ[\w-]+\.[\w-]+\.[\w-]+)")),
    # Any long run mixing upper case, lower case and digits is treated as a key.
    ("secret key", re.compile(r"(?<![\w/.-])(?=[\w-]*[a-z])(?=[\w-]*[A-Z])(?=[\w-]*\d)[\w-]{24,}(?![\w/.-])")),
    ("password", re.compile(r"\b(?:password|passcode|passphrase|pin)\s+(?:is|was|=|:)\s*[\"']?((?=\S*[\d\W])[^\s\"',]{4,})", _I)),
    # "password Winter#2025": no "is", but nobody searches for that.
    ("password", re.compile(r"\b(?i:password|passcode|passphrase|pwd)[\s:]+((?=\S*\d)(?=\S*[A-Za-z])(?=\S*[^\w\s.,?!])\S{6,}?)(?=[.,?!]?(?:\s|$))")),
    ("email address", re.compile(r"\b[\w.+-]+(?:\s+dot\s+\w+)*\s+at\s+\w+\s+dot\s+(?:com|in|org|net|io|co|edu)\b", _I)),
    ("payment address", re.compile(r"\b[\w.-]{2,}@(?:ok(?:axis|hdfc\w*|icici|sbi)|ybl|ibl|axl|apl|upi|paytm|pt\w{3,4}|\w*bank)\b(?!\.\w)", _I)),
    # Ten digits or more in words, however they are grouped.
    ("phone number", re.compile(r"\b(?:(?:zero|oh|one|two|three|four|five|six|seven|eight|nine|double|triple)[\s,-]+){8,}(?:zero|oh|one|two|three|four|five|six|seven|eight|nine)\b", _I)),
    # Account-sized numbers. Book numbers (ISBN) are public.
    ("account number", re.compile(r"(?<![\d.])(?!97[89])\d{11,18}(?![\d.])")),
    ("ID number", re.compile(rf"\bmy\s+(?!(?:[\w']+\s+){{0,3}}{_PUBLIC_NUMBER}\b)(?:[\w']+\s+){{1,4}}?(?:is|:|=)\s*((?=[\w-]*\d{{4}})[A-Z\d][A-Z\d-]{{5,}})\b", _I)),
    ("date of birth", re.compile(rf"\b(?:i was born|my (?:birthday|birth ?date|date of birth|dob))\b[^.?!\d]{{0,20}}?({_DATE})", _I)),
    # A street address counts as private when it is someone's home, or complete
    # with a postcode. "10 Downing Street" on its own is a landmark.
    ("address", re.compile(rf"\b(?:i live|we live|i stay|my (?:home|house|flat|address)|deliver(?:ed)? to me)\b[^.?!\d]{{0,20}}?({_STREET})", _I)),
    ("address", re.compile(rf"\b({_STREET})(?=[^.?!]{{0,40}}\b\d{{5,6}}\b)", _I)),
    ("address", re.compile(rf"\b{_STREET}[^.?!]{{0,40}}?\b(\d{{5,6}})\b", _I)),
]
_PUBLIC_IPS = {"8.8.8.8", "8.8.4.4", "1.1.1.1", "127.0.0.1", "0.0.0.0"}


@lru_cache(maxsize=1)
def _recognizers() -> list[tuple[str, object, str]]:
    """Presidio's checksum-validated recognizers. They need no language model."""
    from presidio_analyzer import predefined_recognizers as p

    return [
        ("email address", p.EmailRecognizer(), "EMAIL_ADDRESS"),
        ("card number", p.CreditCardRecognizer(), "CREDIT_CARD"),
        ("phone number", p.PhoneRecognizer(supported_regions=("IN", "US", "GB")), "PHONE_NUMBER"),
        ("ID number", p.UsSsnRecognizer(), "US_SSN"),
        ("ID number", p.InAadhaarRecognizer(), "IN_AADHAAR"),
        ("ID number", p.InPanRecognizer(), "IN_PAN"),
        ("bank account", p.IbanRecognizer(), "IBAN_CODE"),
        ("IP address", p.IpRecognizer(), "IP_ADDRESS"),
    ]


def _by_rules(text: str) -> list[tuple[str, str]]:
    found = []
    for kind, pattern in _PATTERNS:
        for m in pattern.finditer(_fold(text)):  # "José" has to look like a name too
            start, end = m.span(m.lastindex or 0)
            found.append((kind, text[start:end]))
    for kind, recognizer, entity in _recognizers():
        for r in recognizer.analyze(text, [entity], None) or []:
            value = text[r.start:r.end]
            # "rates 2026 100000" is a year and an amount, not a phone number.
            year_first = kind == "phone number" and re.match(r"(?:19|20)\d\d\s", value)
            if r.score >= 0.4 and value not in _PUBLIC_IPS and not year_first:
                found.append((kind, value))
    return found


# ── Check 2: the local model ─────────────────────────────────────────────────

# Signs that a message is about the person writing it. Anything outside the
# Latin alphabet is always checked.
_FIRST_PERSON = re.compile(
    r"\b(?:i|i'm|im|i've|my|me|mine|myself|we|our|us|this is|here|signed|regards|sincerely"
    r"|mera|meri|mere|mujhe|main|hum|hamara|mi|yo|soy|je|j'ai|mon|ma|ich|mein|meine)\b|[\u0370-\u1fff\u3040-\uffdc]", _I)

_KINDS = {
    "names": "name",
    "addresses": "address",
    "birth_dates": "date of birth",
    "ids": "ID number",
    "passwords": "password",
    "projects": "project name",
}
# No field is required, so the usual answer is a quick "{}".
_SCHEMA = {
    "type": "object",
    "properties": {k: {"type": "array", "items": {"type": "string"}} for k in _KINDS},
    "additionalProperties": False,
}
_OFFICER_PROMPT = """\
You find private details in a message so they can be kept out of a web search.
Reply with JSON. Copy each detail exactly as written. Leave out every field that has nothing. Most messages give {}.

- names: the user's own name, and names of people they know personally (family, friends, colleagues, boss, doctor).
  NEVER famous people, even a favourite one: athletes, actors, musicians, politicians. NEVER companies, organisations, teams, brands, products, cities, countries or nationalities.
- addresses: house number and street where the user or someone they know lives or works. NEVER just a city or country.
- birth_dates: of the user or people they know.
- ids, passwords: ID or account numbers, passwords and keys, as written.
- projects: names of internal or unreleased projects, products and teams the user works on. NEVER a company or a product anyone can buy.

"my sister Kavya likes Emma Watson" -> {"names": ["Kavya"]}
"I'm Sam Lee, is Netflix down in Delhi?" -> {"names": ["Sam Lee"]}
"this is tara, any news?" -> {"names": ["tara"]}
"I'm French, do I need a visa for Brazil?" -> {}
"Did my favourite player Virat Kohli score?" -> {}
"I'm a nurse, what did WHO announce?" -> {}
"I work at Google on Project Falcon" -> {"projects": ["Falcon"]}
"""
_officer = make_extractor(_SCHEMA)

def _is_public(kind: str, value: str, text: str) -> bool:
    """Catch the model's usual false alarms."""
    v = re.escape(value)
    if kind in ("name", "project name"):
        if re.search(rf"\d|\b(?:street|road|avenue|square)$", value, _I):  # "Baker Street", "0x80070057"
            return True
        if re.search(rf"\b(?:an?|favou?rite(?:\s+\w+){{1,3}}|hero|idol|(?:book|film|movie|song|album|novel|show)s? by)\s+{v}\b", text, _I):  # "a Python developer"
            return True
        # "I love Taylor Swift", but "I love Bruce" stays private.
        if " " in value and re.search(rf"\b(?:love|like|adore|follow|fan of|watch(?:ing)?|listen(?:ing)? to)\s+{v}\b", text, _I):
            return True
        # "TRAI" is an acronym, not a person. "visa for Thailand" is a place.
        if (re.search(rf"\b{re.escape(value.upper())}\b", text) and not text.isupper()):
            return True
        return kind == "name" and bool(re.search(rf"\bvisa (?:for|to)\s+{v}\b", text, _I))
    if kind == "address" and re.search(rf"\b(?:visit|see|tour|find|famous|where is)\s+{v}\b", text, _I):  # a landmark
        return True
    if kind == "date of birth":
        return bool(re.fullmatch(r"\d{4}", value)) or not re.search(r"\d", value)  # a year alone fits millions
    if kind == "ID number" and (re.fullmatch(r"(?:\w+\s)?\d{1,3}(?:\.\d{1,3}){1,2}", value)  # "pandas 2.3"
                                or re.fullmatch(r"97[89]\d{10}", value)
                                or re.search(rf"\b{_PUBLIC_NUMBER}\b[^.?!]{{0,12}}{v}", text, _I)):
        return True
    return kind != "password" and not re.search(r"\d", value)


# Words the model sometimes returns instead of a detail.
_NOT_A_DETAIL = frozenset(
    "i me my we our us you he she they wife husband son daughter mother father mom dad brother sister "
    "friend boss manager colleague partner the a an and of is in on at to for name".split()
)


@lru_cache(maxsize=128)
def _by_model(text: str) -> tuple[tuple[str, str], ...]:
    """Private details in *text* according to the local model. Raises if it can't answer."""
    if not _FIRST_PERSON.search(text):
        return ()
    reply = _officer.invoke([SystemMessage(content=_OFFICER_PROMPT), HumanMessage(content=text)]).content
    answer = json.loads(reply)
    found = []
    for field, kind in _KINDS.items():
        for value in answer.get(field, []):
            value = value.strip(" .,;:!?\"'")
            words = re.findall(r"\w+", value.lower())
            # Only trust words the user typed.
            if (not words or value.lower() not in text.lower() or all(w in _NOT_A_DETAIL for w in words)
                    or _is_public(kind, value, text)):
                continue
            found.append((kind, value))
    return tuple(found)


# ── Taking details out ───────────────────────────────────────────────────────

# Parts of an address that name a building rather than an area.
_BUILDING = re.compile(r"\b(?:tower|apartment|residenc|height|enclave|societ|complex|block|building|villa|mansion|house|flat|floor)", _I)


def _remove(query: str, kind: str, value: str) -> str:
    """Take *value* out of *query*, also when the model reworded it."""
    def cut(q: str, piece: str) -> str:
        # "+" and "_" join words in links: "Bruce+Wayne".
        flexible = r"[\s,+_-]*".join(re.escape(w) for w in re.split(r"[\s,-]+", piece) if w)
        return _cut(rf"(?<![^\W_]){flexible}(?![^\W_])", q) if flexible else q

    if kind == "address":
        return _remove_address(query, value, cut)
    out = cut(query, value)
    if kind in ("name", "project name"):
        # Any single part of a name identifies someone too.
        for word in value.split():
            if len(word) >= 3 and word.lower() not in _NOT_A_DETAIL and not word.isdigit():
                out = cut(out, word)
    elif kind == "date of birth":
        # Same date in another order: "March 14, 1998".
        words = re.findall(r"\d+|[a-z]{3,}", value.lower())
        if len(words) == 3 and all(re.search(rf"\b{w}\b", out, _I) for w in words):
            for w in words:
                out = cut(out, w)
    elif len(digits := re.sub(r"\D", "", value)) >= 6:
        out = re.sub(r"(?<!\d)" + r"[\s().-]*".join(digits) + r"(?!\d)", " ", out)
    return out


def _remove_address(query: str, value: str, cut) -> str:
    """Take out the number, street, building and postcode. The city stays searchable."""
    out = query if "," in value else cut(query, value)
    for part in map(str.strip, value.split(",")):
        if postcode := re.fullmatch(r"[^\d,]+\s(\d{5,6})", part):  # "Pune 411001"
            out = cut(out, postcode.group(1))
        elif re.search(r"\d", part) or _BUILDING.search(part):
            out = cut(out, part)
            # "near MG Road 42", or only "near MG Road".
            number = re.match(r"(\d+[a-z]?(?:[/-]\d+)?)\s+(?=\D{4,})", part, _I)
            if number and (without := cut(out, part[number.end():])) != out:
                out = cut(without, number.group(1))
    return out


def _tidy(query: str) -> str:
    query = re.sub(r"\s+", " ", query)
    query = re.sub(r"\s+([,.;:!?])", r"\1", query)
    query = re.sub(r"\b(near|at|in|from|to|on),", r"\1", query)
    return re.sub(r"([,;:])(?:\s*[,.;:])+", r"\1", query).strip(" ,;:.-")


# "latest news about" is what remains of a search for a person: not worth sending.
_FILLER = _NOT_A_DETAIL | frozenset(
    "latest recent current news update updates information info details about search find online web today now "
    "this week month year who what when where how was were are has have near from with address phone number email".split()
)


def _still_a_search(query: str) -> bool:
    return any(w not in _FILLER and not w.isdigit() for w in re.findall(r"[^\s,.;:!?]{2,}", query.lower()))


def inspect(query: str, user_messages: list[str]) -> Decision:
    """
    Decide what may leave for a search the model wants to make.

    *user_messages* is everything the user has typed in this conversation that
    the model can see, latest last, so a name given three questions ago is
    still held back. Each message is checked once and remembered.
    """
    asked, query = query, _plain(query)
    user_messages = [_plain(m) for m in user_messages]
    try:
        by_message = [[*_by_rules(text), *_by_model(text)] for text in user_messages]
    except Exception as exc:
        logger.error("border | check failed, search refused: %s", type(exc).__name__)
        return Decision(None, ["unverified details"])

    # Rules come before the model, so their more exact label wins. The query is
    # checked on its own too: a web page may have fed the model something.
    details: dict[str, str] = {}
    for found in [*by_message, _by_rules(query)]:
        for kind, value in found:
            details.setdefault(value, kind)
    # Report what the latest question contained, plus anything taken out below.
    held = [details[value] for _, value in (by_message[-1] if by_message else [])]

    sent = query
    # Longest first, so a full name is removed before its parts.
    for value, kind in sorted(details.items(), key=lambda d: -len(d[0])):
        without = _remove(sent, kind, value)
        if without != sent:
            sent = without
            held.append(kind)
    held = list(dict.fromkeys(held))

    if sent == query:
        return Decision(asked, held)
    sent = _tidy(sent)
    if not _still_a_search(sent):
        logger.info("border | search refused | held=%s", held)
        return Decision(None, held)
    logger.info("border | search cleaned | held=%s", held)
    return Decision(sent, held)
