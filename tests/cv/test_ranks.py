import pytest

from app.cv.normalizer import normalize
from app.cv.ranks import RANK_VALUES, rank


EXPECTED_RANKS = (
    'Master', 'Chief Officer (CO)', 'Second Officer (2O)', 'Third Officer (3O)',
    'Chief Engineer (CE)', 'First Engineer (1E)', 'Second Engineer (2E)',
    'Third Engineer (3E)', 'Electrical Engineer', 'Boatswain (BSN)',
    'Able Seaman (AB)', 'Ordinary Seaman (OS)', 'No.1 Oiler (1OLR)',
    'Oiler (OLR)', 'Fitter (FTR)', 'Deck Cadet (DC)', 'Engine Cadet (EC)',
    'Radio Officer (RO)', 'Wiper (WPR)', 'Electrical Rating', 'Motor Man',
    'Chief Cook (CCK)', 'Cook (CK)', 'Mess Boy', 'Apprentice Officer',
    'Apprentice Engineer', 'Secretary', 'Senior Office Manager', 'Office Manager',
    'Steward / Stewardess', 'Hotel Director', 'Team Manager', 'Carpenter',
    'Laundary', 'Photographer',
)


def test_backend_rank_list_is_exact():
    assert RANK_VALUES == EXPECTED_RANKS


@pytest.mark.parametrize('label', EXPECTED_RANKS)
def test_backend_labels_round_trip(label):
    assert rank(label) == label
    assert rank(label.lower()) == label


@pytest.mark.parametrize('raw,expected', [
    ('CAPT', 'Master'), ('C/O', 'Chief Officer (CO)'),
    ('c . o .', 'Chief Officer (CO)'), ('Chief Mate', 'Chief Officer (CO)'),
    ('2O', 'Second Officer (2O)'), ('2 / O', 'Second Officer (2O)'),
    ('3/O', 'Third Officer (3O)'), ('C/E', 'Chief Engineer (CE)'),
    ('1/E', 'First Engineer (1E)'), ('1st Engineer', 'First Engineer (1E)'),
    ('2E', 'Second Engineer (2E)'), ('2/E', 'Second Engineer (2E)'),
    ('3/E', 'Third Engineer (3E)'), ('E/E', 'Electrical Engineer'),
    ('BSN', 'Boatswain (BSN)'), ('BOSUN', 'Boatswain (BSN)'),
    ('AB', 'Able Seaman (AB)'), ('A/B', 'Able Seaman (AB)'),
    ('ABLE SEAFARER', 'Able Seaman (AB)'), ('O/S', 'Ordinary Seaman (OS)'),
    ('O 5', 'Ordinary Seaman (OS)'), ('O/5', 'Ordinary Seaman (OS)'), ('05', 'Ordinary Seaman (OS)'),
    ('1/OLR', 'No.1 Oiler (1OLR)'), ('No. 1 Oiler', 'No.1 Oiler (1OLR)'),
    ('OLR', 'Oiler (OLR)'), ('DLR', 'Oiler (OLR)'), ('FTR', 'Fitter (FTR)'),
    ('D/C', 'Deck Cadet (DC)'), ('E/C', 'Engine Cadet (EC)'),
    ('R/O', 'Radio Officer (RO)'), ('WIPPER', 'Wiper (WPR)'),
    ('WPR', 'Wiper (WPR)'), ('WIPR', 'Wiper (WPR)'),
    ('ETR', 'Electrical Rating'), ('M/M', 'Motor Man'),
    ('CCK', 'Chief Cook (CCK)'), ('C/C', 'Chief Cook (CCK)'), ('CK', 'Cook (CK)'),
    ('MESSMAN', 'Mess Boy'), ('A/O', 'Apprentice Officer'),
    ('A/E', 'Apprentice Engineer'), ('SEC', 'Secretary'),
    ('SOM', 'Senior Office Manager'), ('OM', 'Office Manager'),
    ('Steward', 'Steward / Stewardess'), ('Stewardess', 'Steward / Stewardess'),
    ('HD', 'Hotel Director'), ('TM', 'Team Manager'), ('CARP', 'Carpenter'),
    ('Laundry', 'Laundary'), ('PHOTOG', 'Photographer'),
    ('A|B', 'Able Seaman (AB)'), ('A1B', 'Able Seaman (AB)'),
    ('A\u2191B', 'Able Seaman (AB)'), ('A \u2b06 B', 'Able Seaman (AB)'),
    ('C|O', 'Chief Officer (CO)'), ('C1O', 'Chief Officer (CO)'),
    ('C\u2191O', 'Chief Officer (CO)'), ('O|S', 'Ordinary Seaman (OS)'),
    ('O1S', 'Ordinary Seaman (OS)'), ('2|O', 'Second Officer (2O)'),
    ('2\u2191O', 'Second Officer (2O)'), ('21O', 'Second Officer (2O)'),
    ('1|E', 'First Engineer (1E)'), ('11E', 'First Engineer (1E)'),
    ('1E', 'First Engineer (1E)'), ('1OLR', 'No.1 Oiler (1OLR)'),
])
def test_rank_aliases(raw, expected):
    assert rank(raw) == expected


@pytest.mark.parametrize('separator', ['|','1','\u2191','\u2b06'])
@pytest.mark.parametrize('slash_code,expected', [
    ('C/O','Chief Officer (CO)'), ('2/O','Second Officer (2O)'),
    ('3/O','Third Officer (3O)'), ('C/E','Chief Engineer (CE)'),
    ('1/E','First Engineer (1E)'), ('2/E','Second Engineer (2E)'),
    ('3/E','Third Engineer (3E)'), ('E/E','Electrical Engineer'),
    ('B/S/N','Boatswain (BSN)'), ('A/B','Able Seaman (AB)'),
    ('O/S','Ordinary Seaman (OS)'), ('1/OLR','No.1 Oiler (1OLR)'),
    ('O/L/R','Oiler (OLR)'), ('F/T/R','Fitter (FTR)'),
    ('D/C','Deck Cadet (DC)'), ('E/C','Engine Cadet (EC)'),
    ('R/O','Radio Officer (RO)'), ('W/P/R','Wiper (WPR)'),
    ('E/T/R','Electrical Rating'), ('M/M','Motor Man'),
    ('C/C/K','Chief Cook (CCK)'), ('C/K','Cook (CK)'),
    ('M/B','Mess Boy'), ('A/O','Apprentice Officer'),
    ('A/E','Apprentice Engineer'), ('S/E/C','Secretary'),
    ('S/O/M','Senior Office Manager'), ('O/M','Office Manager'),
    ('S/T/W/D','Steward / Stewardess'), ('H/D','Hotel Director'),
    ('T/M','Team Manager'), ('C/A/R/P','Carpenter'),
    ('P/H/O/T/O/G','Photographer'),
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
    'Bar Waiter', 'Assistant Bar Waiter', 'officer', 'engineer', 'O1R',
    'AB / OS', 'Chief Officer (2O)', 'possibly nonsense', 'unlisted hotel rank',
    'Bar1Waiter',
])
def test_readable_unknown_ranks_pass_through(raw):
    assert rank(raw) == raw


def test_unknown_rank_is_null_in_personal_field_and_preserved_in_experience():
    result=normalize({
        'forms':[{'key':'Rank','value':'Bar Waiter'}], 'lines':[],
        'tables':[{'rows':[
            ['NAME OF VESSEL','RANK','G.R.T'],
            ['MV ONE','Bar Waiter','100'],
            ['MV TWO','A1B','200'],
        ]}],
    })
    assert result['rank'] is None
    assert [e['rankPosition'] for e in result['experience']]==['Bar Waiter','Able Seaman (AB)']


@pytest.mark.parametrize(('raw_rank', 'raw_birthplace', 'expected_rank', 'expected_birthplace'), [
    ('3E Thannatbin', '1986,10,15', 'Third Engineer (3E)', 'Thannatbin'),
    ('Second Engineer New Yangon', None, 'Second Engineer (2E)', 'New Yangon'),
    ('3E Thannatbin', 'Yangon', 'Third Engineer (3E)', 'Yangon'),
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
    assert result['rank'] == 'Chief Officer (CO)'
    assert [e['rankPosition'] for e in result['experience']] == [
        'Able Seaman (AB)', None, 'Second Engineer (2E)', 'Second Engineer (2E)',
    ]
    parsed['forms'][0]['value'] = 'unreadable'
    assert normalize(parsed)['rank'] is None
