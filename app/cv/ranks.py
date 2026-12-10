"""Map OCR rank names and codes to the backend rank enum."""
import re


_RANKS = (
    ('MASTER', ('captain', 'capt', 'ship master')),
    ('CHIEF_OFFICER', ('Chief Officer (CO)', 'CO', 'chief mate', 'first officer', '1st officer', '1O', 'cheif officer')),
    ('SECOND_OFFICER', ('Second Officer (2O)', '2O', 'second mate', '2nd officer', '2nd mate')),
    ('THIRD_OFFICER', ('Third Officer (3O)', '3O', 'third mate', '3rd officer', '3rd mate')),
    ('CHIEF_ENGINEER', ('Chief Engineer (CE)', 'CE', 'chief eng', 'cheif engineer')),
    ('FIRST_ENGINEER', ('First Engineer (1E)', '1E', 'first eng', '1st engineer', '1st eng')),
    ('SECOND_ENGINEER', ('Second Engineer (2E)', '2E', 'second eng', '2nd engineer', '2nd eng')),
    ('THIRD_ENGINEER', ('Third Engineer (3E)', '3E', 'third eng', '3rd engineer', '3rd eng')),
    ('ELECTRICAL_ENGINEER', ('electrical eng', 'electric engineer', 'electrical officer', 'electro technical officer', 'ETO', 'E/E')),
    ('BOATSWAIN', ('Boatswain (BSN)', 'BSN', 'bosun', 'bos n', "bos'n", 'boatswan')),
    ('ABLE_SEAMAN', ('Able Seaman (AB)', 'AB', 'able seafarer', 'able bodied seaman', 'able bodied seafarer')),
    ('ORDINARY_SEAMAN', ('Ordinary Seaman (OS)', 'OS', 'ordinary seafarer', 'O 5', '05')),
    ('NO_1_OILER', ('No.1 Oiler (1OLR)', '1OLR', 'number one oiler', 'no one oiler', 'first oiler', '1st oiler', '1 oiler')),
    ('FITTER', ('Fitter (FTR)', 'FTR')),
    ('OILER', ('Oiler (OLR)', 'OLR', 'DLR')),
    ('DECK_CADET', ('Deck Cadet (DC)', 'DC')),
    ('ENGINE_CADET', ('Engine Cadet (EC)', 'EC', 'engineering cadet')),
    ('WIPER', ('Wiper (WPR)', 'WPR', 'wipper', 'wipr')),
    ('ELECTRICAL_TRAINING_RATING', ('Electrical Rating', 'electric rating', 'electro technical rating', 'ETR', 'electrical trainee rating')),
    ('CHIEF_COOK', ('Chief Cook (CCK)', 'CCK', 'C/C')),
    ('SECOND_COOK', ('2nd cook', '2 cook', 'cook 2')),
    ('THIRD_COOK', ('3rd cook', '3 cook', 'cook 3')),
    ('SECOND_CREW_COOK', ('2nd crew cook', '2 crew cook', 'crew cook 2')),
    ('COOK', ('Cook (CK)', 'CK')),
    ('MESS_MAN', ('mess attendant',)),
    ('MESS_BOY', ('M/B',)),
    ('APPRENTICE_OFFICER', ('A/O', 'apprentice deck officer')),
    ('APPRENTICE_ENGINEER', ('A/E', 'engineering apprentice')),
    ('CABIN_MANAGER', ('cabin mgr',)),
    ('HOTEL_GENERAL_MANAGER', ('HGM', 'hotel general mgr', 'general hotel manager')),
    ('ASSISTANT_CABIN_MANAGER', ('asst cabin manager', 'assistant cabin mgr')),
    ('FRONT_ADMIN_OFFICER', ('front administrative officer', 'front admin off')),
    ('SECURITY', ('security guard', 'security officer', 'ship security officer')),
    ('FRONT_SUPERVISOR', ('front desk supervisor', 'front office supervisor', 'front supv')),
    ('CABIN_SUPERVISOR', ('cabin supv',)),
    ('STEWARD', ('STWD', 'Steward / Stewardess')),
    ('STEWARDESS', ('ship stewardess',)),
    ('PUBLIC_BATH', ('public bath attendant', 'public bathroom attendant')),
    ('STORE_KEEPER', ('stores keeper', 'store room keeper')),
    ('CRUISE_STAFF', ('cruise activities staff',)),
    ('TAILOR', ('ship tailor',)),
    ('CARPENTER', ('CARP', 'ship carpenter')),
    ('CHIEF_LAUNDRY', ('chief laundryman', 'chief laundry attendant', 'laundry chief')),
    ('LAUNDRY', ('Laundary', 'laundryman', 'laundry attendant', 'laundry worker')),
    ('HEAD_WAITER', ('head dining waiter',)),
    ('WAITER', ('dining room waiter', 'restaurant waiter')),
    ('WAITRESS', ('dining room waitress', 'restaurant waitress')),
    ('PHOTOGRAPHER', ('PHOTOG', 'ship photographer')),
    ('MEDICAL_OFFICER', ('ship doctor', 'ship physician', 'ship medical officer')),
    ('NURSE', ('ship nurse', 'registered nurse', 'RN')),
    ('RECEPTIONIST', ('front desk receptionist', 'reception clerk')),
    ('BAR_WAITER', ('bar server',)),
    ('HOUSEKEEPER', ('ship housekeeper', 'cabin housekeeper')),
    ('COMMIS', ('commis chef', 'commis cook')),
    ('CASINO_STAFF', ('casino attendant', 'casino dealer', 'croupier')),
    ('BAR_TENDER', ('bar keeper', 'barman', 'barmaid')),
    ('DISH_WASHER', ('dishwashing attendant', 'dish washer attendant')),
    ('PLUMBER', ('ship plumber', 'marine plumber')),
    ('OTHER', ('Radio Officer (RO)', 'radio officer', 'radio operator', 'R/O',
               'motor man', 'M/M', 'pumpman', 'donkeyman', 'chief steward',
               'fourth engineer', '4th engineer', '4E', 'junior engineer', 'purser',
               'Secretary', 'SEC', 'Senior Office Manager', 'SOM',
               'Office Manager', 'OM', 'Hotel Director', 'HD', 'Team Manager', 'TM')),
)


def _key(value):
    if re.search(r"[^a-zA-Z0-9\s./()&'_\-]", value):
        return None
    return re.sub(r'[^a-z0-9]', '', value.lower())


RANK_VALUES = tuple(label for label, _ in _RANKS)
# Shared by every rank alias: |, 1, and either up arrow can be an OCR slash.
OCR_SLASH_SEPARATOR = re.compile(r'(?<=[A-Za-z0-9])\s*[|1\u2191\u2b06]\s*(?=[A-Za-z])')
RANK_ALIASES = {}
for _label, _aliases in _RANKS:
    for _alias in (_label, *_aliases):
        _normalized = _key(_alias)
        if _normalized in RANK_ALIASES and RANK_ALIASES[_normalized] != _label:
            raise ValueError(f'Ambiguous rank alias: {_alias}')
        RANK_ALIASES[_normalized] = _label


def rank(value):
    """Return the enum for a recognized rank or None for unrecognized text."""
    if not isinstance(value, str) or not value.strip():
        return None
    raw = value.strip()
    known = RANK_ALIASES.get(_key(raw))
    if known:
        return known
    return RANK_ALIASES.get(_key(OCR_SLASH_SEPARATOR.sub('/', raw)))
