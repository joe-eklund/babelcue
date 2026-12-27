"""Language code normalization: 'eng', 'en-US' and 'English' all become 'en'."""

import re

# ISO 639-1 | ISO 639-2 and other codes seen in the wild | English name
_TABLE = """
ar|ara|arabic
bg|bul|bulgarian
bn|ben|bengali
bs|bos|bosnian
ca|cat|catalan
cs|ces cze|czech
cy|cym wel|welsh
da|dan|danish
de|deu ger|german
el|ell gre|greek
en|eng|english
es|spa esp|spanish
et|est|estonian
eu|eus baq|basque
fa|fas per|persian
fi|fin|finnish
fr|fra fre|french
ga|gle|irish
gl|glg|galician
gu|guj|gujarati
he|heb iw|hebrew
hi|hin|hindi
hr|hrv scr|croatian
hu|hun|hungarian
hy|hye arm|armenian
id|ind|indonesian
is|isl ice|icelandic
it|ita|italian
ja|jpn jap|japanese
ka|kat geo|georgian
kk|kaz|kazakh
km|khm|khmer
kn|kan|kannada
ko|kor|korean
la|lat|latin
lt|lit|lithuanian
lv|lav|latvian
mk|mkd mac|macedonian
ml|mal|malayalam
mn|mon|mongolian
mr|mar|marathi
ms|msa may|malay
nl|nld dut|dutch
no|nor nob nno nb nn|norwegian
pa|pan|punjabi
pl|pol|polish
pt|por pob pb|portuguese
ro|ron rum|romanian
ru|rus|russian
sk|slk slo|slovak
sl|slv|slovenian
sq|sqi alb|albanian
sr|srp scc|serbian
sv|swe|swedish
sw|swa|swahili
ta|tam|tamil
te|tel|telugu
th|tha|thai
tl|tgl fil|tagalog
tr|tur|turkish
uk|ukr|ukrainian
ur|urd|urdu
vi|vie|vietnamese
zh|zho chi cmn|chinese
"""

_CODES: dict[str, str] = {}
_NAMES: dict[str, str] = {}
for _line in _TABLE.strip().splitlines():
    _two, _aliases, _name = _line.split("|")
    for _alias in (_two, *_aliases.split()):
        _CODES[_alias] = _two
    _NAMES[_name] = _two

# Tags that carry no usable language.
_UNUSABLE = {"und", "mis", "mul", "zxx", "unk", "unknown", "xx", "qaa"}


def normalize(tag: str | None) -> str | None:
    """Return a canonical code, or None if the tag names no usable language."""
    if not tag:
        return None
    value = tag.strip().lower()
    base = value.replace("_", "-").split("-")[0]
    if not base or base in _UNUSABLE:
        return None
    if value in _NAMES:
        return _NAMES[value]
    if base in _CODES:
        return _CODES[base]
    # Rare but valid ISO 639-3 codes are kept as they are.
    return base if len(base) == 3 and base.isascii() and base.isalpha() else None


# Labels that say something about the audio, though they name no language.
NO_SPEECH, MULTIPLE = "zxx", "mul"


def of_audio(tag: str | None) -> str | None:
    """normalize(), but these two labels are kept. See classify/rules.py for their meaning."""
    base = (tag or "").strip().lower().replace("_", "-").split("-")[0]
    return base if base in (NO_SPEECH, MULTIPLE) else normalize(tag)


def named_in(title: str | None) -> list[str]:
    """The languages that a title such as 'Japanese and English' names, in its order."""
    words = re.findall(r"[a-z]+", (title or "").lower())
    return list(dict.fromkeys(_NAMES[w] for w in words if w in _NAMES))


def from_filename_token(token: str) -> str | None:
    """Stricter than normalize(): only known codes, as tokens can be any word."""
    value = token.strip().lower()
    base = value.replace("_", "-").split("-")[0]
    return _NAMES.get(value) or _CODES.get(base)
