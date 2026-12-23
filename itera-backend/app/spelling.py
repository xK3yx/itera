"""British and American spellings as one word.

Only for comparing: nothing here changes what a person reads or what is sent to a search. Words are
turned into one form (mostly the American), which needn't be a real word, as both sides get the same.
"""
import re

_OUR = re.compile(r"(col|behavi|flav|hum|lab|neighb|fav|hon|harb|rum|vap|arm|od|tum|sav|endeav|rig|vig)our")
_RE = re.compile(r"(cent|theat|fib|met|lit|calib|lust|spect)(?:re(?=s?$|d$|glass|board|work|piece|fold)|r(?=ing$))")
_DOUBLED_L = re.compile(
    r"(model|travel|label|cancel|level|signal|panel|tunnel|fuel|channel|counsel|marvel|pedal|shovel|towel"
    r"|jewel|dial|equal)l(?=(?:ed|ing|er|ers)$)"
)
_ISE = re.compile(r"^([a-z]{3,})is(e|es|ed|ing|er|ers|able|ation|ations|ational)$")
_YSE = re.compile(r"(anal|paral|catal|electrol|dial|breathal)ys(?=(?:e|es|ed|ing|er|ers)$)")
# Spelled -ise on both sides of the Atlantic. Checked against the word with its ending put back to "ise".
_ALWAYS_ISE = re.compile(
    r"(?:wise|vise|cise|prise|guise|uise|aise|oise|vertise|chise)$"
    r"|^(?:sunrise|moonrise|arise|promise|compromise|premise|demise|surmise|despise|paradise|merchandise"
    r"|expertise|treatise|tortoise|mortise|chemise|valise)$"
)
_WHOLE = [(re.compile(pattern), american) for pattern, american in (
    (r"^grey", "gray"),
    (r"^jewellery$", "jewelry"),
    (r"^(catalog|dialog)ue(?=s?$|d$)", r"\1"),
    (r"^(catalog|dialog)uing$", r"\1ing"),
    (r"^programme(?=s?$)", "program"),
    (r"^practis(?=(?:e|es|ed|ing)$)", "practic"),
    (r"^(defen|licen)c(?=(?:e|es|ed|ing)$|eless)", r"\1s"),
    (r"^mould", "mold"),
    (r"^aluminium$", "aluminum"),
    (r"^maths$", "math"),
)]


def _word(word: str) -> str:
    for pattern, american in _WHOLE:
        word = pattern.sub(american, word)
    word = _OUR.sub(r"\1or", word)
    word = _RE.sub(lambda found: found[1] + ("ere" if word[found.end():] == "d" else "er"), word)
    word = _DOUBLED_L.sub(r"\1", word)
    word = _YSE.sub(r"\1yz", word)
    ise = _ISE.match(word)
    if ise and not _ALWAYS_ISE.search(f"{ise[1]}ise"):
        word = f"{ise[1]}iz{ise[2]}"
    return word


def same_spelling(text: str) -> str:
    """The text lower-cased, with each word in one spelling."""
    return re.sub(r"[a-z]+", lambda found: _word(found[0]), text.lower())
