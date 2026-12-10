import pytest

from app.cv.normalizer import normalize
from app.cv.ranks import RANK_VALUES, rank


EXPECTED_RANKS = (
    'MASTER', 'CHIEF_OFFICER', 'SECOND_OFFICER', 'THIRD_OFFICER',
    'CHIEF_ENGINEER', 'FIRST_ENGINEER', 'SECOND_ENGINEER',
    'THIRD_ENGINEER', 'ELECTRICAL_ENGINEER',
    'BOATSWAIN', 'ABLE_SEAMAN', 'ORDINARY_SEAMAN',
    'NO_1_OILER', 'FITTER', 'OILER', 'DECK_CADET', 'ENGINE_CADET', 'WIPER',
    'ELECTRICAL_TRAINING_RATING',
    'CHIEF_COOK', 'SECOND_COOK', 'THIRD_COOK', 'SECOND_CREW_COOK', 'COOK', 'MESS_MAN', 'MESS_BOY',
    'APPRENTICE_OFFICER', 'APPRENTICE_ENGINEER',
    'CABIN_MANAGER', 'HOTEL_GENERAL_MANAGER', 'ASSISTANT_CABIN_MANAGER', 'FRONT_ADMIN_OFFICER',
    'SECURITY', 'FRONT_SUPERVISOR', 'CABIN_SUPERVISOR', 'STEWARD', 'STEWARDESS',
    'PUBLIC_BATH', 'STORE_KEEPER', 'CRUISE_STAFF', 'TAILOR', 'CARPENTER',
    'CHIEF_LAUNDRY', 'LAUNDRY', 'HEAD_WAITER', 'WAITER', 'WAITRESS', 'PHOTOGRAPHER',
    'MEDICAL_OFFICER', 'NURSE', 'RECEPTIONIST', 'BAR_WAITER', 'HOUSEKEEPER', 'COMMIS',
    'CASINO_STAFF', 'BAR_TENDER', 'DISH_WASHER', 'PLUMBER', 'OTHER',
)


def test_backend_rank_list_is_exact():
    assert RANK_VALUES == EXPECTED_RANKS


@pytest.mark.parametrize('label', EXPECTED_RANKS)
def test_backend_labels_round_trip(label):
    assert rank(label) == label
    assert rank(label.lower()) == label


@pytest.mark.parametrize('raw,expected', [
    ('CAPT', 'MASTER'), ('C/O', 'CHIEF_OFFICER'),
    ('c . o .', 'CHIEF_OFFICER'), ('Chief Mate', 'CHIEF_OFFICER'),
    ('2O', 'SECOND_OFFICER'), ('2 / O', 'SECOND_OFFICER'),
    ('3/O', 'THIRD_OFFICER'), ('C/E', 'CHIEF_ENGINEER'),
    ('1/E', 'FIRST_ENGINEER'), ('1st Engineer', 'FIRST_ENGINEER'),
    ('2E', 'SECOND_ENGINEER'), ('2/E', 'SECOND_ENGINEER'),
    ('3/E', 'THIRD_ENGINEER'), ('E/E', 'ELECTRICAL_ENGINEER'),
    ('BSN', 'BOATSWAIN'), ('BOSUN', 'BOATSWAIN'),
    ('AB', 'ABLE_SEAMAN'), ('A/B', 'ABLE_SEAMAN'),
    ('ABLE SEAFARER', 'ABLE_SEAMAN'), ('O/S', 'ORDINARY_SEAMAN'),
    ('O 5', 'ORDINARY_SEAMAN'), ('O/5', 'ORDINARY_SEAMAN'), ('05', 'ORDINARY_SEAMAN'),
    ('1/OLR', 'NO_1_OILER'), ('No. 1 Oiler', 'NO_1_OILER'),
    ('OLR', 'OILER'), ('DLR', 'OILER'), ('FTR', 'FITTER'),
    ('D/C', 'DECK_CADET'), ('E/C', 'ENGINE_CADET'),
    ('R/O', 'OTHER'), ('WIPPER', 'WIPER'),
    ('WPR', 'WIPER'), ('WIPR', 'WIPER'),
    ('ETR', 'ELECTRICAL_TRAINING_RATING'), ('M/M', 'OTHER'),
    ('CCK', 'CHIEF_COOK'), ('C/C', 'CHIEF_COOK'), ('CK', 'COOK'),
    ('MESSMAN', 'MESS_MAN'), ('M/B', 'MESS_BOY'), ('A/O', 'APPRENTICE_OFFICER'),
    ('A/E', 'APPRENTICE_ENGINEER'), ('SEC', 'OTHER'),
    ('SOM', 'OTHER'), ('OM', 'OTHER'),
    ('Steward', 'STEWARD'), ('Stewardess', 'STEWARDESS'),
    ('HD', 'OTHER'), ('TM', 'OTHER'), ('CARP', 'CARPENTER'),
    ('Laundry', 'LAUNDRY'), ('PHOTOG', 'PHOTOGRAPHER'),
    ('A|B', 'ABLE_SEAMAN'), ('A1B', 'ABLE_SEAMAN'),
    ('A\u2191B', 'ABLE_SEAMAN'), ('A \u2b06 B', 'ABLE_SEAMAN'),
    ('C|O', 'CHIEF_OFFICER'), ('C1O', 'CHIEF_OFFICER'),
    ('C\u2191O', 'CHIEF_OFFICER'), ('O|S', 'ORDINARY_SEAMAN'),
    ('O1S', 'ORDINARY_SEAMAN'), ('2|O', 'SECOND_OFFICER'),
    ('2\u2191O', 'SECOND_OFFICER'), ('21O', 'SECOND_OFFICER'),
    ('1|E', 'FIRST_ENGINEER'), ('11E', 'FIRST_ENGINEER'),
    ('1E', 'FIRST_ENGINEER'), ('1OLR', 'NO_1_OILER'),
    ('2nd cook', 'SECOND_COOK'), ('3rd cook', 'THIRD_COOK'), ('2nd crew cook', 'SECOND_CREW_COOK'),
    ('cabin mgr', 'CABIN_MANAGER'), ('HGM', 'HOTEL_GENERAL_MANAGER'),
    ('asst cabin manager', 'ASSISTANT_CABIN_MANAGER'), ('front administrative officer', 'FRONT_ADMIN_OFFICER'),
    ('security guard', 'SECURITY'), ('front desk supervisor', 'FRONT_SUPERVISOR'), ('cabin supv', 'CABIN_SUPERVISOR'),
    ('public bath attendant', 'PUBLIC_BATH'), ('stores keeper', 'STORE_KEEPER'),
    ('cruise activities staff', 'CRUISE_STAFF'), ('ship tailor', 'TAILOR'), ('chief laundryman', 'CHIEF_LAUNDRY'),
    ('head dining waiter', 'HEAD_WAITER'), ('restaurant waiter', 'WAITER'), ('restaurant waitress', 'WAITRESS'),
    ('ship doctor', 'MEDICAL_OFFICER'), ('ship nurse', 'NURSE'), ('front desk receptionist', 'RECEPTIONIST'),
    ('bar server', 'BAR_WAITER'), ('cabin housekeeper', 'HOUSEKEEPER'), ('commis chef', 'COMMIS'),
    ('casino dealer', 'CASINO_STAFF'), ('bartender', 'BAR_TENDER'), ('dishwasher', 'DISH_WASHER'),
    ('ship plumber', 'PLUMBER'), ('pumpman', 'OTHER'), ('4th engineer', 'OTHER'),
])
def test_rank_aliases(raw, expected):
    assert rank(raw) == expected


@pytest.mark.parametrize('separator', ['|','1','\u2191','\u2b06'])
@pytest.mark.parametrize('slash_code,expected', [
    ('C/O','CHIEF_OFFICER'), ('2/O','SECOND_OFFICER'),
    ('3/O','THIRD_OFFICER'), ('C/E','CHIEF_ENGINEER'),
    ('1/E','FIRST_ENGINEER'), ('2/E','SECOND_ENGINEER'),
    ('3/E','THIRD_ENGINEER'), ('E/E','ELECTRICAL_ENGINEER'),
    ('B/S/N','BOATSWAIN'), ('A/B','ABLE_SEAMAN'),
    ('O/S','ORDINARY_SEAMAN'), ('1/OLR','NO_1_OILER'),
    ('O/L/R','OILER'), ('F/T/R','FITTER'),
    ('D/C','DECK_CADET'), ('E/C','ENGINE_CADET'),
    ('R/O','OTHER'), ('W/P/R','WIPER'),
    ('E/T/R','ELECTRICAL_TRAINING_RATING'), ('M/M','OTHER'),
    ('C/C/K','CHIEF_COOK'), ('C/K','COOK'),
    ('M/B','MESS_BOY'), ('A/O','APPRENTICE_OFFICER'),
    ('A/E','APPRENTICE_ENGINEER'), ('S/E/C','OTHER'),
    ('S/O/M','OTHER'), ('O/M','OTHER'),
    ('S/T/W/D','STEWARD'), ('H/D','OTHER'),
    ('T/M','OTHER'), ('C/A/R/P','CARPENTER'),
    ('P/H/O/T/O/G','PHOTOGRAPHER'),
])
def test_ocr_slash_substitutions_apply_to_all_rank_codes(separator,slash_code,expected):
    assert rank(slash_code.replace('/',separator)) == expected
    assert rank(slash_code.replace('/',f' {separator} ').lower()) == expected


@pytest.mark.parametrize('raw', [
    None, '', ' ', 'unknown', 'unreadable', 'illegible', 'N/A', 'none',
    '??', 'X', '2', '123', '\u2191', '|', '--', 'AB\u4e0d', 'a?b!',
])
def test_blank_or_unreadable_ranks_are_null(raw):
    assert rank(raw) is None


@pytest.mark.parametrize('raw', [
    'Assistant Bar Waiter', 'officer', 'engineer', 'O1R',
    'AB / OS', 'Chief Officer (2O)', 'possibly nonsense', 'unlisted hotel rank',
])
def test_unrecognized_text_is_null(raw):
    assert rank(raw) is None


def test_enum_rank_is_used_in_personal_and_experience_fields():
    result=normalize({
        'forms':[{'key':'Rank','value':'Bar Waiter'}], 'lines':[],
        'tables':[{'rows':[
            ['NAME OF VESSEL','RANK','G.R.T'],
            ['MV ONE','Bar Waiter','100'],
            ['MV TWO','A1B','200'],
        ]}],
    })
    assert result['rank'] == 'BAR_WAITER'
    assert [e['rankPosition'] for e in result['experience']]==['BAR_WAITER','ABLE_SEAMAN']


@pytest.mark.parametrize(('raw_rank', 'raw_birthplace', 'expected_rank', 'expected_birthplace'), [
    ('3E Thannatbin', '1986,10,15', 'THIRD_ENGINEER', 'Thannatbin'),
    ('Second Engineer New Yangon', None, 'SECOND_ENGINEER', 'New Yangon'),
    ('3E Thannatbin', 'Yangon', 'THIRD_ENGINEER', 'Yangon'),
    ('AB / OS', 'Yangon', None, 'Yangon'),
    ('Thannatbin', None, None, None),
])
def test_personal_rank_uses_known_rank_prefix_without_birthplace_text(raw_rank, raw_birthplace, expected_rank, expected_birthplace):
    forms = [{'key': 'Rank', 'value': raw_rank}]
    if raw_birthplace:
        forms.append({'key': 'Place of birth', 'value': raw_birthplace})
    result = normalize({'forms': forms, 'lines': [], 'tables': []})
    assert (result['rank'], result['placeOfBirth']) == (expected_rank, expected_birthplace)


def test_personal_and_experience_use_backend_ranks_and_safe_dittos():
    parsed = {
        'forms': [{'key': 'Rank', 'value': 'C/O'}], 'lines': [],
        'tables': [{'rows': [
            ['NAME OF VESSEL', 'RANK', 'G.R.T'],
            ['MV ONE', 'A/B', '100'],
            ['MV TWO', '??', '200'],
            ['MV THREE', '2/E', '300'],
            ['MV FOUR', '\u3003', '400'],
        ]}],
    }
    result = normalize(parsed)
    assert result['rank'] == 'CHIEF_OFFICER'
    assert [e['rankPosition'] for e in result['experience']] == [
        'ABLE_SEAMAN', None, 'SECOND_ENGINEER', 'SECOND_ENGINEER',
    ]
    parsed['forms'][0]['value'] = 'unreadable'
    assert normalize(parsed)['rank'] is None
