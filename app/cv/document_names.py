"""Map qualification document names to the UI's canonical long forms."""
import re
from difflib import SequenceMatcher


DOCUMENT_NAMES = {
    '기초안전/Basic Safety Training': ('BST', 'B5T', 'Basic Safety Training', '기초안전'),
    '선박보안교육(중급)/Designated Security Duty': (
        'DSD', 'D5D', 'Designated Security Duty', 'Designated Security Duties', '선박보안교육(중급)',
    ),
    
    'Ship Security Awareness': ('SSA', 'SSO', 'SSA/SSO', 'SSA/BSO', 'Ship Security Officer'),
    '당직부원/Watch Keeping (COQ II/4, III/4)': ('WATCHKEEPING', '당직부원'),
    '선원수첩/Seaman Book (MM)': ('SEAMAN BOOK', "SEAMAN'S BOOK", '선원수첩'),
    'Consolidated MARPOL 73/78 Course': ('CMC', 'Consolidated MARPOL Course'),
    'Proficiency in Survival Craft & Rescue Boat': (
        'PSCRB', 'Proficiency in Survival Craft and Rescue Boat',
        'Proficiency in Survival Craft and Rescue Boats', 'Proficiency in Survival Craft & Rescue Boats',
    ),
    'Able Seafarer Engine': ('A.S.E', 'A.5.E'),
    'Able Seafarer Deck': ('A.S.D', 'A.5.D'),
}


def _key(value):
    return re.sub(r'[\W_]+', '', value.casefold())


_ALIASES = {
    _key(alias): label
    for label, aliases in DOCUMENT_NAMES.items()
    for alias in (label, *aliases)
}
_FUZZY_CODES = ('ssasso', 'watchkeeping', 'seamanbook', 'seamansbook', 'pscrb')
_PASSTHROUGH_NAMES = {"SEAFARER'S IDENTITY DOCUMENT ( SID )"}
_PASSTHROUGH_KEYS = {_key(name) for name in _PASSTHROUGH_NAMES}


def normalize_document_name(value):
    if not value:
        return value
    key = _key(value)
    if key in _PASSTHROUGH_KEYS:
        return value
    exact = _ALIASES.get(key)
    if exact:
        return exact

    base = _key(re.sub(r'(?:\s*\([^()]*\))+\s*$', '', value))
    base = re.sub(r'^(watchkeeping)(?:coq)?[i1l]+4(?:[i1l]+4)?$', r'\1', base)
    base = re.sub(r'^(seamans?book)(?:mm|cdc)$', r'\1', base)
    exact = _ALIASES.get(base)
    if exact:
        return exact

    # A one-letter change in a three-letter code can name another certificate.
    # Use explicit OCR aliases for those codes and approximate longer forms only.
    scores = {}
    for code in _FUZZY_CODES:
        if abs(len(base) - len(code)) <= 1:
            label = _ALIASES[code]
            similarity = SequenceMatcher(None, base, code).ratio()
            scores[label] = max(scores.get(label, 0), similarity)
    ranked = sorted(((score, label) for label, score in scores.items()), reverse=True)
    if ranked:
        score, label = ranked[0]
        runner_up = ranked[1][0] if len(ranked) > 1 else 0
        if score >= 0.8 and score - runner_up >= 0.1:
            return label
    return value
