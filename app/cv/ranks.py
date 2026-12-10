"""Map known ranks to backend labels; preserve readable new ranks for UI review."""
import re


# Labels must match the backend exactly, including its spelling of "Laundary".
_RANKS = (
    ('Master', ('captain', 'capt', 'ship master')),
    ('Chief Officer (CO)', ('chief mate', 'first officer', '1st officer', '1O', 'C/O', '1/O', 'cheif officer')),
    ('Second Officer (2O)', ('second mate', '2nd officer', '2nd mate')),
    ('Third Officer (3O)', ('third mate', '3rd officer', '3rd mate')),
    ('Chief Engineer (CE)', ('chief eng', 'C/E', 'cheif engineer')),
    ('First Engineer (1E)', ('first eng', '1st engineer', '1st eng')),
    ('Second Engineer (2E)', ('second eng', '2nd engineer', '2nd eng')),
    ('Third Engineer (3E)', ('third eng', '3rd engineer', '3rd eng')),
    ('Electrical Engineer', ('electrical eng', 'electric engineer', 'electrical officer', 'electro technical officer', 'ETO', 'E/E')),
    ('Boatswain (BSN)', ('bosun', 'bos n', "bos'n", 'boatswan')),
    ('Able Seaman (AB)', ('able seafarer', 'able bodied seaman', 'able bodied seafarer')),
    ('Ordinary Seaman (OS)', ('ordinary seafarer', 'O 5', '05')),
    ('No.1 Oiler (1OLR)', ('no 1 oiler', 'number one oiler', 'no one oiler', 'first oiler', '1st oiler', '1 oiler')),
    ('Oiler (OLR)', ('DLR',)),  # Observed OCR transcription of OLR.
    ('Fitter (FTR)', ()),
    ('Deck Cadet (DC)', ()),
    ('Engine Cadet (EC)', ('engineering cadet',)),
    ('Radio Officer (RO)', ('radio operator',)),
    ('Wiper (WPR)', ('wipper', 'wipr')),
    ('Electrical Rating', ('electric rating', 'electro technical rating', 'ETR')),
    ('Motor Man', ('motorman', 'M/M')),
    ('Chief Cook (CCK)', ('C/C',)),
    ('Cook (CK)', ()),
    ('Mess Boy', ('messboy', 'messman', 'mess man', 'M/B')),
    ('Apprentice Officer', ('A/O',)),
    ('Apprentice Engineer', ('A/E',)),
    ('Secretary', ('SEC',)),
    ('Senior Office Manager', ('SOM',)),
    ('Office Manager', ('OM',)),
    ('Steward / Stewardess', ('steward', 'stewardess', 'STWD')),
    ('Hotel Director', ('HD',)),
    ('Team Manager', ('TM',)),
    ('Carpenter', ('CARP',)),
    ('Laundary', ('laundry', 'laundryman', 'laundry man')),
    ('Photographer', ('PHOTOG',)),
)


def _key(value):
    # Do not turn unreadable/non-Latin fragments into a valid short code.
    if re.search(r"[^a-zA-Z0-9\s./()&'_\-]", value):
        return None
    return re.sub(r'[^a-z0-9]', '', value.lower())


RANK_VALUES = tuple(label for label, _ in _RANKS)
# Shared by every rank alias: |, 1, and either up arrow can be an OCR slash.
OCR_SLASH_SEPARATOR = re.compile(r'(?<=[A-Za-z0-9])\s*[|1\u2191\u2b06]\s*(?=[A-Za-z])')
RANK_ALIASES = {}
for _label, _aliases in _RANKS:
    _title = _label.split(' (')[0]
    _code = re.search(r'\(([^)]+)\)$', _label)
    for _alias in (_label, _title, *_aliases, *([_code.group(1)] if _code else [])):
        _normalized = _key(_alias)
        if _normalized in RANK_ALIASES and RANK_ALIASES[_normalized] != _label:
            raise ValueError(f'Ambiguous rank alias: {_alias}')
        RANK_ALIASES[_normalized] = _label


def rank(value):
    """Match a complete name/code, ignoring case, spacing, dots and slashes.

    OCR slash substitutions are accepted only when they resolve to a known code.
    Readable new ranks pass through; blanks, placeholders and OCR junk are None.
    """
    if not isinstance(value, str) or not value.strip():
        return None
    raw=value.strip()
    known=RANK_ALIASES.get(_key(raw))
    if known:return known
    # A/B may be read as A|B, A1B or A↑B. Do not replace genuine
    # leading digits in 1E / 1OLR, or rewrite an unrecognized job title.
    repaired=OCR_SLASH_SEPARATOR.sub('/',raw)
    if repaired != raw:
        known=RANK_ALIASES.get(_key(repaired))
        if known:return known
    placeholder=re.sub(r'[\s./_-]+','',raw.lower())
    if placeholder in {'unknown','unreadable','illegible','na','none','null','nil','notavailable','notapplicable'}:
        return None
    if _key(raw) is None or len(re.findall(r'[A-Za-z]',raw))<2:
        return None
    return raw
