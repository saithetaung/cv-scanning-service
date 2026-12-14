import pytest

from app.cv.document_names import normalize_document_name
from app.cv.normalizer import normalize


@pytest.mark.parametrize(('raw', 'expected'), [
    ('BST (Refresher)', '기초안전/Basic Safety Training'),
    ('B5T', '기초안전/Basic Safety Training'),
    ('D.S.D.', '선박보안교육(중급)/Designated Security Duty'),
    ('SSA', 'Ship Security Awareness'),
    ('SSO', 'Ship Security Awareness'),
    ('SSA / SSO (Course)', 'Ship Security Awareness'),
    ('Watchkeeping (111/4)', '당직부원/Watch Keeping (COQ II/4, III/4)'),
    ('WATCH KEEPING 111/4', '당직부원/Watch Keeping (COQ II/4, III/4)'),
    ('WATCHKEPING', '당직부원/Watch Keeping (COQ II/4, III/4)'),
    ('Seaman Book (CDC)', '선원수첩/Seaman Book (MM)'),
    ('SEAMAN BOOK MM', '선원수첩/Seaman Book (MM)'),
    ('CMC', 'Consolidated MARPOL 73/78 Course'),
    ('PSC & RB', 'Proficiency in Survival Craft & Rescue Boat'),
    ('PSCR8', 'Proficiency in Survival Craft & Rescue Boat'),
    ('A.S.E (III/5)', 'Able Seafarer Engine'),
    ('A.S.D.', 'Able Seafarer Deck'),
    ('PSSR', 'PSSR'),
    ('Passport', 'Passport'),
    ("SEAFARER'S IDENTITY DOCUMENT ( SID )", "SEAFARER'S IDENTITY DOCUMENT ( SID )"),
])
def test_document_name_normalization(raw, expected):
    assert normalize_document_name(raw) == expected
    assert normalize_document_name(expected) == expected

    parsed = {'forms': [], 'lines': [], 'tables': [{'rows': [
        ['NAME OF DOCUMENT', 'NO.'],
        [raw, 'TEST123'],
    ]}]}
    qualification, = normalize(parsed)['qualifications']
    assert qualification['qualificationName'] == expected
    assert qualification['licenseNumber'] == 'TEST123'
