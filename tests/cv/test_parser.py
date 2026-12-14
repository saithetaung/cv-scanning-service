import pytest

from app.cv.normalizer import rank,normalize,_is_ditto
from app.cv.ranks import RANK_VALUES
from app.cv.parser import parse_pages

def test_rank_mapping():
    assert rank('WPR')=='WIPER'
    assert rank('WIPR')=='WIPER'
    assert rank('possibly nonsense') is None

def test_forms_extraction():
    parsed={'forms':[{'key':'Full Name','value':'Aung Aung'}], 'tables':[], 'lines':[]}
    result=normalize(parsed)
    assert result['crewName']=='Aung Aung'
    assert result['vesselId'] is None
    assert result['qualifications']==[]

@pytest.mark.parametrize('rank_value, birthplace', [
    ('', ': YANGON. c/p'),
    ('', 'YANGON c/o'),
    ('C/O', 'YANGON. c/p'),
    ('C/P', 'YANGON'),
])
def test_recovers_chief_officer_from_birthplace_spillover(rank_value, birthplace):
    parsed = {'forms': [
        {'key': 'Rank', 'value': rank_value},
        {'key': 'Place of Birth', 'value': birthplace},
    ], 'lines': [], 'tables': []}
    result = normalize(parsed)
    assert result['rank'] == 'CHIEF_OFFICER'
    assert result['placeOfBirth'] == 'YANGON'


@pytest.mark.parametrize('rank_label', RANK_VALUES)
def test_birthplace_spillover_recovers_each_supported_rank(rank_label):
    parsed = {'forms': [{'key': 'Place of Birth', 'value': f'New Yangon. {rank_label}'}],
              'lines': [], 'tables': []}
    result = normalize(parsed)
    assert result['rank'] == rank_label
    assert result['placeOfBirth'] == 'New Yangon'


@pytest.mark.parametrize(('rank_value', 'birthplace', 'expected_rank', 'expected_place'), [
    ('', 'YANGON.A/B', 'ABLE_SEAMAN', 'YANGON'),
    ('', 'YANGON WPR', 'WIPER', 'YANGON'),
    ('', 'Port Said', None, 'Port Said'),
    ('MASTER', 'YANGON A/B', 'MASTER', 'YANGON A/B'),
])
def test_birthplace_spillover_with_codes_and_conflicting_ranks(rank_value, birthplace, expected_rank, expected_place):
    parsed = {'forms': [
        {'key': 'Rank', 'value': rank_value},
        {'key': 'Place of Birth', 'value': birthplace},
    ], 'lines': [], 'tables': []}
    result = normalize(parsed)
    assert (result['rank'], result['placeOfBirth']) == (expected_rank, expected_place)


@pytest.mark.parametrize(('word', 'expected'), [
    ('c/p', 'CHIEF_OFFICER'), ('A/B', 'ABLE_SEAMAN'), ('WPR', 'WIPER'),
])
def test_rank_uses_word_geometry_when_ocr_merges_rank_and_birthplace(word, expected):
    blocks = [
        {'BlockType': 'LINE', 'Text': 'RANK',
         'Geometry': {'BoundingBox': {'Left': .497, 'Top': .135, 'Width': .042, 'Height': .010}}},
        {'BlockType': 'LINE', 'Text': f': YANGON. {word}',
         'Geometry': {'BoundingBox': {'Left': .570, 'Top': .134, 'Width': .131, 'Height': .042}}},
        {'BlockType': 'WORD', 'Text': word,
         'Geometry': {'BoundingBox': {'Left': .616, 'Top': .134, 'Width': .034, 'Height': .020}}},
    ]
    parsed = parse_pages([(1, {'Blocks': blocks})])
    parsed['forms'] = [{'key': 'Rank', 'value': ''}, {'key': 'Place of Birth', 'value': 'YANGON'}]
    result = normalize(parsed)
    assert (result['rank'], result['placeOfBirth']) == (expected, 'YANGON')

    parsed['words'][0]['page'] = 2
    assert normalize(parsed)['rank'] is None


@pytest.mark.parametrize(('raw', 'expected'), [('*', None), (' .❋ - ', None), ('0', '0'), ('2.0', '2')])
def test_child_count_ignores_punctuation_only_marks(raw, expected):
    parsed = {'forms': [{'key': 'No of children', 'value': raw}], 'lines': [], 'tables': []}
    assert normalize(parsed)['noOfChild'] == expected


def test_academic_year_preserves_raw_form_and_adjacent_ocr_values():
    blocks = [
        {'BlockType': 'LINE', 'Text': 'YEAR',
         'Geometry': {'BoundingBox': {'Left': .10, 'Top': .30, 'Width': .05, 'Height': .02}}},
        {'BlockType': 'LINE', 'Text': ': 3rd Yr',
         'Geometry': {'BoundingBox': {'Left': .18, 'Top': .30, 'Width': .08, 'Height': .02}}},
    ]
    parsed = parse_pages([(1, {'Blocks': blocks})])
    assert normalize(parsed)['academicYear'] == '3rd Yr'
    parsed['forms'] = [{'key': 'YEAR :', 'value': 'u'}]
    assert normalize(parsed)['academicYear'] == 'u'
    parsed['forms'].append({'key': 'Academic Year', 'value': '2020 / 21'})
    assert normalize(parsed)['academicYear'] == '2020 / 21'
    assert normalize(parse_pages([(1, {'Blocks': blocks[:1]})]))['academicYear'] is None


def test_academic_year_reads_merged_label_and_text_past_form_border():
    blocks = [
        {'BlockType': 'LINE', 'Text': ': Maritime CollegeYEAR : 2000',
         'Geometry': {'BoundingBox': {'Left': .25, 'Top': .30, 'Width': .60, 'Height': .02}}},
        {'BlockType': 'LINE', 'Text': '→ 2023',
         'Geometry': {'BoundingBox': {'Left': .90, 'Top': .301, 'Width': .08, 'Height': .02}}},
        {'BlockType': 'LINE', 'Text': 'Other row',
         'Geometry': {'BoundingBox': {'Left': .90, 'Top': .33, 'Width': .08, 'Height': .02}}},
    ]
    parsed = parse_pages([(1, {'Blocks': blocks})])
    assert normalize(parsed)['academicYear'] == '2000 → 2023'
    parsed['forms'] = [{'key': 'YEAR', 'value': '2000'}]
    assert normalize(parsed)['academicYear'] == '2000 → 2023'
    parsed['forms'] = [{'key': 'University', 'value': 'Maritime CollegeYEAR : 2000 → 2023'}]
    parsed['lines'] = []
    assert normalize(parsed)['academicYear'] == '2000 → 2023'


def test_academic_year_recovers_ocr_label_joined_to_school_name():
    parsed = {
        'forms': [
            {'key': 'NAME OF SCHOOL :', 'value': 'Maritime Collage/EAR'},
            {'key': 'COURSE :', 'value': 'Marine Engine (CD-46)'},
        ],
        'lines': [{'text': 'NAME OF SCHOOL : Maritime Collage/EAR : 2000-02023'}],
        'tables': [],
    }
    result = normalize(parsed)
    assert result['nameOfSchool'] == 'Maritime Collage'
    assert result['nameOfUniversity'] is None
    assert result['course'] == 'Marine Engine (CD-46)'
    assert result['academicYear'] == '2000 → 2023'


def test_religion_from_form_or_adjacent_line():
    blocks = [
        {'BlockType': 'LINE', 'Text': 'RELIGION',
         'Geometry': {'BoundingBox': {'Left': .048, 'Top': .198, 'Width': .075, 'Height': .010}}},
        {'BlockType': 'LINE', 'Text': ':',
         'Geometry': {'BoundingBox': {'Left': .207, 'Top': .201, 'Width': .004, 'Height': .008}}},
        {'BlockType': 'LINE', 'Text': 'Buddhist',
         'Geometry': {'BoundingBox': {'Left': .242, 'Top': .199, 'Width': .137, 'Height': .023}}},
    ]
    parsed = parse_pages([(1, {'Blocks': blocks})])
    assert normalize(parsed)['religion'] == 'Buddhism'
    parsed['forms'].append({'key': 'RELIGION :', 'value': 'Hindu'})
    assert normalize(parsed)['religion'] == 'Hinduism'
    assert normalize(parse_pages([(1, {'Blocks': blocks[:2]})]))['religion'] is None


@pytest.mark.parametrize(('raw', 'expected'), [
    ('buddha', 'Buddhism'), ('Budhist', 'Buddhism'), ('Y BaDDhiso', 'Buddhism'),
    ('chrriistan', 'Christianity'), ('Christain', 'Christianity'), ('Muslim', 'Islam'),
    ('Hindu', 'Hinduism'), ('Jewish', 'Judaism'), ('Sikh', 'Sikhism'),
    ('none', 'No Religion'), ('Other', 'Other'), ('*', None),
    ('unknown', None), ('not Buddhist', None),
])
def test_religion_matches_ui_labels(raw, expected):
    parsed = {'forms': [{'key': 'Religion', 'value': raw}], 'lines': [], 'tables': []}
    assert normalize(parsed)['religion'] == expected


def test_cv_measurement_labels_from_textract():
    parsed = {
        'forms': [
            {'key': 'INCH WEIGTH :', 'value': '63 KG'},
            {'key': 'B.M.I-', 'value': '27'},
        ],
        'tables': [],
        'lines': [],
    }
    result = normalize(parsed)
    assert result['weight'] == 63
    assert result['bmi'] == 27
    assert result['height'] is None

    parsed['forms'].append({'key': 'INCH HEIGHT :', 'value': '67 in'})
    assert normalize(parsed)['height'] == 67

def test_wife_name_and_relationship():
    parsed = {
        'forms': [
            {'key': 'Full Name', 'value': 'Test Seafarer'},
            {'key': 'Name', 'value': 'Test Spouse'},
            {'key': 'Relationship', 'value': 'Wife'},
        ],
        'tables': [],
        'lines': [],
    }
    result = normalize(parsed)
    assert result['crewName'] == 'Test Seafarer'
    assert result['familyName'] == 'Test Spouse'
    assert result['relation'] == 'Wife'

    parsed['forms'].pop()
    assert normalize(parsed)['familyName'] == 'Test Spouse'
    parsed['forms'][-1] = {'key': "Wife's Name", 'value': 'Labeled Spouse'}
    assert normalize(parsed)['familyName'] == 'Labeled Spouse'

def test_relationship_from_separate_ocr_lines():
    value = {
        'BlockType': 'LINE', 'Text': ':- wife',
        'Geometry': {'BoundingBox': {'Left': 0.805, 'Top': 0.253, 'Width': 0.095, 'Height': 0.022}},
    }
    label = {
        'BlockType': 'LINE', 'Text': 'RELATIONSHIP :',
        'Geometry': {'BoundingBox': {'Left': 0.622, 'Top': 0.258, 'Width': 0.138, 'Height': 0.011}},
    }
    parsed = parse_pages([(1, {'Blocks': [value, label]})])
    assert normalize(parsed)['relation'] == 'wife'

    parsed['forms'].append({'key': 'Relationship', 'value': 'Husband'})
    assert normalize(parsed)['relation'] == 'Husband'

    parsed = parse_pages([(1, {'Blocks': [label]}), (2, {'Blocks': [value]})])
    assert normalize(parsed)['relation'] is None


def test_relationship_corrects_observed_handwriting_error():
    label = {'BlockType': 'LINE', 'Text': 'RELATIONSHIP :',
             'Geometry': {'BoundingBox': {'Left': .592, 'Top': .293, 'Width': .106, 'Height': .009}}}
    value = {'BlockType': 'LINE', 'Text': 'Drivife',
             'Geometry': {'BoundingBox': {'Left': .731, 'Top': .290, 'Width': .074, 'Height': .019}}}
    assert normalize(parse_pages([(1, {'Blocks': [label, value]})]))['relation'] == 'wife'
    assert normalize(parse_pages([(1, {'Blocks': [value]})]))['relation'] is None


def test_qualification_table():
    parsed={'forms':[], 'lines':[], 'tables':[{'rows':[
        ['NAME OF DOCUMENT','NO.','DATE OF ISSUE','DATE OF EXPIRY'],
        ['Passport','AB123','01/02/2025','01/02/2030']]}]}
    out=normalize(parsed)['qualifications'][0]
    assert out['qualificationName']=='Passport'
    assert out['traningDate']=='2025-02-01'
    assert out['expireDate']=='2030-02-01'
    assert out['licenseNumber']=='AB123'

@pytest.mark.parametrize(('raw', 'expected'), [
    ('ML. ML.174', 'ML.174'),
    ('ML. ML. ML.174', 'ML.174'),
    ('ML.174', 'ML.174'),
    ('ML. AB.174', 'ML. AB.174'),
])
def test_passport_and_license_remove_duplicate_ocr_prefix(raw, expected):
    parsed = {'forms': [{'key': 'Passport No', 'value': raw}], 'lines': [], 'tables': []}
    assert normalize(parsed)['passportNo'] is None

    parsed['forms'][0]['value'] = 'OTHER123'
    parsed['tables'] = [{'rows': [
        ['NAME OF DOCUMENT', 'NO.', 'DATE OF ISSUE'],
        ['Passport', raw, '16.Jan-2026'],
    ]}]
    result = normalize(parsed)
    assert result['qualifications'][0]['licenseNumber'] == expected
    assert result['passportNo'] == expected


def test_qualification_ignores_isolated_expiry_year_spillover():
    parsed = {'forms': [], 'lines': [], 'tables': [{'rows': [
        ['NAME OF DOCUMENT', 'NO.', 'DATE OF ISSUE', 'DATE OF EXPIRY'],
        ['DSD', 'DKP123', '5 May 2025', '19 Aug 2029'],
        ['CMC', '', '', '2029'],
        ['OTHER', '', '', '19 Aug 2029'],
        ['PSCRB', 'PSC123', '8 Apr 2025', '2029'],
        ['CERT', 'CERT123', '8 Apr 2025', ''],
    ]}]}
    records = normalize(parsed)['qualifications']
    assert [row['expireDate'] for row in records] == ['19 Aug 2029', None, '19 Aug 2029', None, None]
    assert records[-1]['licenseNumber'] == 'CERT123'
    assert records[-1]['traningDate'] == '8 Apr 2025'


def test_qualification_corrects_dkp_prefix_ocr():
    parsed = {'forms': [], 'lines': [], 'tables': [{'rows': [
        ['NAME OF DOCUMENT', 'NO.', 'DATE OF ISSUE'],
        ['II/4', '1 KP 123456', '16.Jan-2026'],
        ['DSD', '1KQ123456', '16.Jan-2026'],
    ]}]}
    assert [q['licenseNumber'] for q in normalize(parsed)['qualifications']] == ['DKP 123456', '1KQ123456']


def test_qualification_repairs_observed_dkp_prefix_variants():
    parsed = {'forms': [{'key': 'Rank', 'value': '05'}], 'lines': [], 'tables': [{'rows': [
        ['NAME OF DOCUMENT', 'NO.', 'DATE OF ISSUE'],
        ['DSD', 'KP122567', '25.Jun-2026'],
        ['BST', 'DKP122567', '25.Jun-2026'],
        ['SSA', '! KP122567', '25.Jun-2026'],
        ['PSC & RB', '( KP122567', '25.Jun-2026'],
        ['OTHER', 'KP99999', '25.Jun-2026'],
    ]}]}
    result = normalize(parsed)
    assert result['rank'] == 'ORDINARY_SEAMAN'
    assert [q['licenseNumber'] for q in result['qualifications']] == ['DKP122567'] * 4 + ['KP99999']


def test_qualification_ditto_marks_inherit_by_column():
    header = ['NAME OF DOCUMENT', 'NO.', 'DATE OF ISSUE', 'DATE OF EXPIRY']
    parsed = {'forms': [], 'lines': [], 'tables': [
        {'rows': [
            header,
            ['BST', 'ERP070395', '16.Jam-2026', '23.NOV-2030'],
            ['SSA/SSO', '"', 'n', 'A'],
            ['DSD', 'u', 'u', 'in'],
            ['PSC & RB', 'u', 'u', 'in'],
            ['OTHER', '။ ။', '', '24.NOV-2030'],
            ['NEXT', '။', '။', 'A'],
            ['LAST', 'A123', '25.NOV-2026', 'in'],
        ]},
        {'rows': [header, ['NEW TABLE', '။', '။', '။']]},
    ]}
    records = normalize(parsed)['qualifications']
    fields = ('licenseNumber', 'traningDate', 'expireDate')
    assert [tuple(record[field] for field in fields) for record in records] == [
        ('ERP070395', '16.Jam-2026', '23.NOV-2030'),
        ('ERP070395', '16.Jam-2026', '23.NOV-2030'),
        ('ERP070395', '16.Jam-2026', '23.NOV-2030'),
        ('ERP070395', '16.Jam-2026', '23.NOV-2030'),
        ('ERP070395', None, '24.NOV-2030'),
        ('ERP070395', None, '24.NOV-2030'),
        ('A123', '25.NOV-2026', '24.NOV-2030'),
        (None, None, None),
    ]


def test_qualification_recognizes_standalone_ditto_variants():
    parsed = {'forms': [], 'lines': [], 'tables': [{'rows': [
        ['NAME OF DOCUMENT', 'NO.', 'DATE OF ISSUE', 'DATE OF EXPIRY'],
        ['BST', 'ERPO70395', '16.Jan-2026', '23.NOV-2030'],
        ['SSA/SSO', 'ERPO70395', '16.Jan-2026', '*'],
        ['DSD', 'ERPO70395', '16.Jan-2026', 'in'],
        ['PSC & RB', 'a', '16.Jan-2026', 'in'],
        ['WATCHKEEPING( III/4)', '11.', 'A', ','],
    ]}]}
    records = normalize(parsed)['qualifications']
    fields = ('licenseNumber', 'traningDate', 'expireDate')
    assert [tuple(record[field] for field in fields) for record in records[1:]] == [
        ('ERPO70395', '16.Jan-2026', '23.NOV-2030'),
        ('ERPO70395', '16.Jan-2026', '23.NOV-2030'),
        ('ERPO70395', '16.Jan-2026', '23.NOV-2030'),
        ('ERPO70395', '16.Jan-2026', '23.NOV-2030'),
    ]


def test_qualification_in_is_standalone_ditto_in_each_column():
    parsed = {'forms': [], 'lines': [], 'tables': [{'rows': [
        ['NAME OF DOCUMENT', 'NO.', 'DATE OF ISSUE', 'DATE OF EXPIRY'],
        ['BST', 'ERP070395', '16.Jam-2026', '23.NOV-2030'],
        ['SSA/SSO', 'in', '17.Jan-2026', '24.NOV-2030'],
        ['DSD', 'DSD123', 'in', '25.NOV-2030'],
        ['PSC & RB', 'PSC456', '18.Jan-2026', 'in'],
    ]}]}
    records = normalize(parsed)['qualifications']
    fields = ('licenseNumber', 'traningDate', 'expireDate')
    assert [tuple(record[field] for field in fields) for record in records[1:]] == [
        ('ERP070395', '17.Jan-2026', '24.NOV-2030'),
        ('DSD123', '17.Jan-2026', '25.NOV-2030'),
        ('PSC456', '18.Jan-2026', '25.NOV-2030'),
    ]


def test_qualification_recognizes_is_and_n_ditto_variants():
    parsed = {'forms': [], 'lines': [], 'tables': [{'rows': [
        ['NAME OF DOCUMENT', 'NO.', 'DATE OF ISSUE', 'DATE OF EXPIRY'],
        ['BST', 'ERP070395', '16.Jam-2026', '23.NOV-2030'],
        ['SSA/BSO', 'is', 'n', 'n'],
        ['DSD', 'n', 'n', 'in'],
    ]}]}
    records = normalize(parsed)['qualifications']
    fields = ('licenseNumber', 'traningDate', 'expireDate')
    assert [tuple(record[field] for field in fields) for record in records[1:]] == [
        ('ERP070395', '16.Jam-2026', '23.NOV-2030'),
        ('ERP070395', '16.Jam-2026', '23.NOV-2030'),
    ]


@pytest.mark.parametrize('mark', ['။', '။ ။', '"', '“', '”', '〃', '*', 'in', 'A', '11.', ',', 'is', 'n', 'u'])
def test_qualification_ditto_marks_apply_to_all_columns(mark):
    header = ['NAME OF DOCUMENT', 'NO.', 'DATE OF ISSUE', 'DATE OF EXPIRY']
    source = ['ERP070395', '16.Jam-2026', '23.NOV-2030']
    for column in range(len(source)):
        row = source.copy()
        row[column] = mark
        if mark in {'is', 'n', 'u'}:
            row[(column + 1) % len(source)] = '။'
        parsed = {'forms': [], 'lines': [], 'tables': [
            {'rows': [header, ['BST', *source], ['DSD', *row]]},
        ]}
        result = normalize(parsed)['qualifications'][1]
        assert [result[field] for field in ('licenseNumber', 'traningDate', 'expireDate')] == source


def test_qualification_infers_unseen_ditto_fragments_from_row_pattern():
    parsed = {'forms': [], 'lines': [], 'tables': [{'rows': [
        ['NAME OF DOCUMENT', 'NO.', 'DATE OF ISSUE', 'DATE OF EXPIRY'],
        ['BST', 'ERP070395', '16.Jam-2026', '23.NOV-2030'],
        ['DSD', 'zz', '^', '24.NOV-2030'],
        ['PSC & RB', 'ABCD', '17.Jan-2026', 'qq'],
        ['OTHER', 'X5678', '', '25.NOV-2030'],
        ['', '', '', ''],
        ['AFTER GAP', '။', '။', '။'],
    ]}]}
    records = normalize(parsed)['qualifications']
    fields = ('licenseNumber', 'traningDate', 'expireDate')
    assert [tuple(record[field] for field in fields) for record in records[1:]] == [
        ('ERP070395', '16.Jam-2026', '24.NOV-2030'),
        ('ABCD', '17.Jan-2026', 'qq'),
        ('X5678', None, '25.NOV-2030'),
        (None, None, None),
    ]


def test_sea_service_table():
    parsed={'forms':[], 'lines':[], 'tables':[{'rows':[
        ['NAME OF VESSEL','RANK','KIND OF SHIP','GRT','SIGN ON','SIGN OFF'],
        ['MV HANTHAR','WPR','Bulk','6522','01/01/2024','30/05/2024']]}]}
    out=normalize(parsed)['experience'][0]
    assert out['rankPosition']=='WIPER'
    assert out['vesselName']=='MV HANTHAR'
    assert out['startDate']=='2024-01-01'


def test_kind_of_ship_and_grt_merged_in_one_cell():
    parsed={'forms':[], 'lines':[], 'tables':[{'rows':[
        ['NAME OF VESSEL','RANK','KIND OF SHIP','GRT','SIGN ON','SIGN OFF'],
        ['MV ALPHA','WPR','Bulk Carrier 9936','','01/01/2024','30/05/2024'],
        ['MV BETA','WPR','Bulk','6522','01/01/2024','30/05/2024']]}]}
    out=normalize(parsed)['experience']
    assert out[0]['shipType']=='Bulk Carrier'
    assert out[0]['grt']=='9936'
    assert out[0]['kw'] is None
    assert out[1]['shipType']=='Bulk'
    assert out[1]['grt']=='6522'
    assert out[1]['kw'] is None


def test_second_header_line_in_experience_table_is_dropped():
    parsed={'forms':[], 'lines':[], 'tables':[{'rows':[
        ['NAME OF VESSEL','RANK','KIND OF SHIP','GRT','SIGN ON','SIGN OFF'],
        ['ROUTE','RANK','G.R.T','K.W','SIGN ON','SIGN OFF'],
        ['MV BETA','WPR','Bulk','6522','01/01/2024','30/05/2024']]}]}
    out=normalize(parsed)['experience']
    assert [e['vesselName'] for e in out]==['MV BETA']
    assert out[0]['grt']=='6522'


def test_group_header_above_real_column_labels_and_text_in_grt_column():
    parsed={'forms':[], 'lines':[], 'tables':[{'rows':[
        ['', '', 'Kind of SHIP', 'Type of ENG', 'VESSEL', 'SIGN ON', 'TOTAL SEA'],
        ['NAME OF VESSEL', 'RANK', 'G.R.T', 'K.W', 'ROUTE', 'SIGN OFF', 'SERVICE'],
        ['MV BETA', 'WPR', 'G/C 6522', '3900', 'F.G.', '30/05/2024', '10M']]}]}
    out=normalize(parsed)['experience']
    assert len(out)==1
    assert out[0]['vesselName']=='MV BETA'
    assert out[0]['shipType']=='G/C'
    assert out[0]['grt']=='6522'
    assert out[0]['kw']=='3900'
    assert out[0]['vesselRoute']=='F.G.'


def test_ship_type_written_on_row_above_vessel_in_grt_column():
    parsed={'forms':[], 'lines':[], 'tables':[{'rows':[
        ['NAME OF VESSEL','RANK','G.R.T','K.W','ROUTE','SIGN OFF','SERVICE'],
        ['','','BULKCARRIER','','','',''],
        ['MV GAMMA','A/B','11743','5180','O.G','30/05/2024','7M']]}]}
    out=normalize(parsed)['experience']
    assert len(out)==1
    assert out[0]['vesselName']=='MV GAMMA'
    assert out[0]['shipType']=='BULKCARRIER'
    assert out[0]['grt']=='11743'


def test_stacked_sign_on_off_and_ship_grt_columns():
    parsed={'forms':[], 'lines':[], 'tables':[{'rows':[
        ['NAME OF VESSEL','RANK','Kind of SHIP / G.R.T','Type of ENG / K.W','VESSEL ROUTE','SIGN - ON / SIGN - OFF','TOTAL SEA SERVICE'],
        ['','FITTER','G/C','5970','','24.04.2025',''],
        ['MV DELTA','A/B','11743','5180','O.G','30.05.2025','7M']]}]}
    out=normalize(parsed)['experience']
    assert len(out)==1
    assert out[0]['vesselName']=='MV DELTA'
    assert out[0]['shipType']=='G/C'
    assert out[0]['grt']=='11743'
    assert out[0]['kw']=='5180'
    assert out[0]['startDate']=='2025-04-24'
    assert out[0]['endDate']=='2025-05-30'


def test_ocr_garbled_header_keeps_label_above_for_dates():
    parsed={'forms':[], 'lines':[], 'tables':[{'rows':[
        ['', '', 'Kind of SHIP', 'Type of ENG', 'VESSEL', 'SIGN ON', 'TOTAL SEA'],
        ['NAME OF VESSEL', 'RANK', 'G.R.T', 'K.W', 'ROUTE', 'BIGN OFF', 'SERVICE'],
        ['', 'A/B', 'BULK CARRIER', '', '', '17-04-2024', ''],
        ['MV HS GLORY', '', '11743', '5180', 'O.G', '15.05.2024', '1 month']]}]}
    out=normalize(parsed)['experience']
    assert len(out)==1
    assert out[0]['vesselName']=='MV HS GLORY'
    assert out[0]['shipType']=='BULK CARRIER'
    assert out[0]['grt']=='11743'
    assert out[0]['startDate']=='2024-04-17'
    assert out[0]['endDate']=='2024-05-15'


def test_experience_ditto_marks_take_value_from_previous_vessel():
    parsed={'forms':[], 'lines':[], 'tables':[{'rows':[
        ['NAME OF VESSEL','RANK','G.R.T','SIGN OFF','REASON','OFFICER','RATING'],
        ['','','BULK CARRIER','03-05-2023','complete','CHINESE','MYANMAR'],
        ['MV ONE','A/B','35906','23-12-2023','contract','',''],
        ['MV TWO','A/B','25388','19-02-2023','и い','и い','и .'],
        ['MV THREE','A/B','18061','08-12-2021','n -','い','٠'],
        ['MV FOUR','A/B','22861','06-03-2018','CC','KOREAN','MYANMAR']]}]}
    out=normalize(parsed)['experience']
    assert [e['vesselName'] for e in out]==['MV ONE','MV TWO','MV THREE','MV FOUR']
    assert out[0]['remarks']=='complete contract'
    assert out[0]['officer']=='CHINESE' and out[0]['rating']=='MYANMAR'
    # Remarks, officer and rating are no longer ditto columns: raw marks are kept.
    assert (out[1]['remarks'],out[1]['officer'],out[1]['rating'])==(None,None,None)  # not ditto columns: junk dropped
    assert (out[2]['remarks'],out[2]['officer'],out[2]['rating'])==(None,None,None)  # not ditto columns: junk dropped
    assert (out[3]['remarks'],out[3]['officer'])==('CC','KOREAN')
    # Rank is a ditto column: a ditto rank takes the row above.
    rank_rows={'rows':[['NAME OF VESSEL','RANK','G.R.T'],['MV A','OLR','1'],['MV B','n -','2'],['MV C','A/B','3']]}
    ranks=[e['rankPosition'] for e in normalize({'forms':[],'lines':[],'tables':[rank_rows]})['experience']]
    assert ranks==['OILER','OILER','ABLE_SEAMAN']


def test_owner_myanmar_agent_column_is_company_name():
    parsed={'forms':[], 'lines':[], 'tables':[{'rows':[
        ['', '', 'Kind of SHIP', 'SIGN ON', 'OWNER'],
        ['NAME OF VESSEL', 'RANK', 'G.R.T', 'BIGN OFF', 'MYANMAR AGENT'],
        ['', 'A/B', 'BULK CARRIER', '26-08-2019', 'FAIR WAY co.'],
        ['MV ONE', '', '33126', '19-08-2020', 'YAN BOW'],
        ['MV TWO', 'A/B', '22861', '06-03-2018', 'a -']]}]}
    out=normalize(parsed)['experience']
    assert out[0]['companyName']=='FAIR WAY co. / YAN BOW'
    assert out[1]['companyName']=='FAIR WAY co. / YAN BOW'


def test_ocr_rank_header_and_oiler_abbreviations_are_mapped():
    # Scan read the RANK header as 'BANK' and OILER as 'OLR' / 'DLR'.
    parsed={'forms':[], 'lines':[], 'tables':[{'rows':[
        ['NAME OF VESSEL','BANK','G.R.T','SIGN OFF'],
        ['MV ONE','OLR','35906','23-12-2023'],
        ['MV TWO','DLR','25388','19-02-2023']]}]}
    out=normalize(parsed)['experience']
    assert [e['rankPosition'] for e in out]==['OILER','OILER']


def test_sign_on_and_sign_off_in_one_cell_are_split():
    # Scan put both dates in the SIGN OFF column, e.g. '21.1.2016 23.6.2016'.
    parsed={'forms':[], 'lines':[], 'tables':[{'rows':[
        ['NAME OF VESSEL','RANK','G.R.T','SIGN OFF'],
        ['MV ONE','OLR','35906','21.1.2016 23.6.2016'],
        ['MV TWO','OLR','25388','31. 8. 2019']]}]}
    out=normalize(parsed)['experience']
    assert (out[0]['startDate'],out[0]['endDate'])==('2016-01-21','2016-06-23')
    assert out[1]['endDate']=='2019-08-31' and out[1]['startDate'] is None


def test_remark_codes_with_two_letters_are_kept():
    # Remarks codes such as 'ac' or 'C.C' are real values; marks like 'n -' stay dittos.
    assert not _is_ditto('ac','remarks') and not _is_ditto('C. C','remarks')
    assert _is_ditto('n -','remarks') and _is_ditto('и .','remarks')
    assert _is_ditto('ac') and not _is_ditto('ABCD','remarks')
    parsed={'forms':[], 'lines':[], 'tables':[{'rows':[
        ['NAME OF VESSEL','RANK','REASON'],
        ['MV ONE','OLR','C.C'],
        ['MV TWO','OLR','ac']]}]}
    out=normalize(parsed)['experience']
    assert [e['remarks'] for e in out]==['C.C','ac']


def test_remark_code_ocr_variants_are_one_code():
    from app.cv.normalizer import _clean_remark_code
    assert _clean_remark_code('F:C')=='F.C' and _clean_remark_code('F. C')=='F.C'
    assert _clean_remark_code('F.C, C.C')=='F.C,C.C' and _clean_remark_code('C.C')=='C.C'
    assert _clean_remark_code('C C')=='CC' and _clean_remark_code('F:C,C.C')=='F.C,C.C'
    assert _clean_remark_code('complete contract')=='complete contract'


def test_ditto_rule_is_one_to_three_characters():
    # 1 to 3 characters (spaces ignored) is a ditto; 4+ characters is real text.
    for v in ['MYANMAR','ABCD','so So','']: assert not _is_ditto(v)
    for v in ['и い','и .','n -','h .','٠','い','〃','--','u','ABC','MA']: assert _is_ditto(v)
    # Digits are never dittos, whatever the length.
    assert not _is_ditto('12') and not _is_ditto('1A')
    # 'CC' (Complete Contract) is a real value, not a ditto.
    assert not _is_ditto('CC') and not _is_ditto('C.C') and not _is_ditto('c.c')


def test_short_company_fragments_are_dittos_of_row_above():
    parsed={'forms':[], 'lines':[], 'tables':[{'rows':[
        ['NAME OF VESSEL','RANK','G.R.T','OWNER / MYANMAR AGENT'],
        ['MV ONE','A/B','35906','G - with us co.'],
        ['MV TWO','A/B','18061','So'],
        ['MV THREE','A/B','33126','Se'],
        ['MV FOUR','A/B','22861','u']]}]}
    out=normalize(parsed)['experience']
    assert [e['companyName'] for e in out]==['G - with us co.']*4


def test_four_char_company_ocr_fragment_is_not_ditto_any_more():
    # Company ditto limit is 3 characters (after removing spaces). A 4-character OCR fragment is not a ditto,
    # and company gets the Latin-only cleanup, so only 'u' is left, which is not a value: null.
    parsed={'forms':[], 'lines':[], 'tables':[{'rows':[
        ['NAME OF VESSEL','RANK','G.R.T','OWNER / MYANMAR AGENT'],
        ['MV ONE','A/B','35906','G - with us co.'],
        ['MV TWO','A/B','18061','منا u']]}]}
    out=normalize(parsed)['experience']
    assert [e['companyName'] for e in out]==['G - with us co.',None]


def test_non_latin_ocr_junk_is_dropped_from_experience_columns_except_rank_and_company():
    parsed={'forms':[], 'lines':[], 'tables':[{'rows':[
        ['NAME OF VESSEL','RANK','ROUTE','OFFICER'],
        ['MV ONE','A/B','ما','ما'],
        ['MV TWO','A/B','ما  Singapore','Chief ما']]}]}
    out=normalize(parsed)['experience']
    assert out[0]['vesselRoute'] is None and out[0]['officer'] is None
    assert out[1]['vesselRoute']=='Singapore' and out[1]['officer']=='Chief'
    assert [e['rankPosition'] for e in out]==['ABLE_SEAMAN','ABLE_SEAMAN']


def test_sign_dates_with_comma_and_missing_separator_are_split_and_parsed():
    # OCR wrote '.' as ',' and dropped one separator: both dates must still split and parse.
    parsed={'forms':[], 'lines':[], 'tables':[{'rows':[
        ['NAME OF VESSEL','RANK','G.R.T','SIGN ON / OFF'],
        ['MV ONE','A/B','35906','2610,2025 27,07,2026'],
        ['MV TWO','A/B','18061','31,02,2026 01,03,2026']]}]}
    out=normalize(parsed)['experience']
    assert (out[0]['startDate'],out[0]['endDate'])==('2025-10-26','2026-07-27')
    assert out[1]['startDate']=='31,02,2026'  # 31 February is not a date: raw OCR kept
    assert out[1]['endDate']=='2026-03-01'


def test_reversed_layout_keeps_grt_and_dates_with_their_vessel():
    # Name and ship type on one row, GRT / kW / sign-off on the row below; the next vessel follows.
    parsed={'forms':[], 'lines':[], 'tables':[{'rows':[
        ['NAME OF VESSEL','RANK','KIND OF SHIP','G.R.T','K.W','SIGN ON / OFF'],
        ['MV ONE','E/E','CONTAINER','','WARTSILA','05/02/2025'],
        ['','','','45159','SRT-FLEX 25040','04/11/2025'],
        ['MV TWO','E/E','CONTAINER','','MAN','05/01/2022'],
        ['','','','9870','MEB 6700','28/11/2022']]}]}
    out=normalize(parsed)['experience']
    assert [e['vesselName'] for e in out]==['MV ONE','MV TWO']
    assert (out[0]['shipType'],out[0]['grt'],out[0]['startDate'],out[0]['endDate'])==('CONTAINER','45159','2025-02-05','2025-11-04')
    assert (out[1]['shipType'],out[1]['grt'],out[1]['startDate'],out[1]['endDate'])==('CONTAINER','9870','2022-01-05','2022-11-28')


def test_name_fragment_on_grt_row_still_pairs_with_vessel_above():
    # The GRT row's name cell holds only 'M.V' (a spill-over of the name above), so it is a continuation.
    parsed={'forms':[], 'lines':[], 'tables':[{'rows':[
        ['NAME OF VESSEL','RANK','KIND OF SHIP','G.R.T','K.W','SIGN ON / OFF'],
        ['MV NOBLE SW','3/E','G/C','','B&W 6135','14/04/2017'],
        ['M.V','3/E','','8451','MC 3900','20/01/2018']]}]}
    out=normalize(parsed)['experience']
    assert len(out)==1
    assert (out[0]['vesselName'],out[0]['shipType'],out[0]['grt'],out[0]['startDate'],out[0]['endDate'])==('MV NOBLE SW','G/C','8451','2017-04-14','2018-01-20')


def test_total_sea_service_is_kept_as_string():
    parsed={'forms':[], 'lines':[], 'tables':[{'rows':[
        ['NAME OF VESSEL','RANK','G.R.T','SIGN OFF','TOTAL SEA SERVICE'],
        ['MV ONE','E/E','35906','23-12-2023','10M 23D'],
        ['MV TWO','E/E','25388','19-02-2023','9M'],
        ['MV THREE','E/E','18061','08-12-2021','']]}]}
    out=normalize(parsed)['experience']
    assert [e['totalMonths'] for e in out]==['10M 23D','9M',None]


def test_vessel_name_on_two_lines_is_one_vessel():
    # Upper line of the name sits on the ship type / sign-on row (no GRT, kW, months); the lower line on the GRT row.
    parsed={'forms':[], 'lines':[], 'tables':[{'rows':[
        ['NAME OF VESSEL','RANK','KIND OF SHIP / G.R.T','K.W','SIGN ON / OFF','OWNER / MYANMAR AGENT','TOTAL SEA SERVICE'],
        ['MV. ONE','A/B','BULK CARRIER','7300 kw','03/05/2023','G CO.',''],
        ['','','35906','','23/12/2023','','7 months'],
        ['ALPHA','','BULK CARRIER','','25/07/2018','T.P co.',''],
        ['MV. BETA','A/B','50617','12950 KW','06/04/2019','YANGON','9 months']]}]}
    out=normalize(parsed)['experience']
    assert [e['vesselName'] for e in out]==['MV. ONE','MV. ALPHA BETA']
    v=out[1]
    assert (v['startDate'],v['endDate'],v['shipType'],v['grt'])==('2018-07-25','2019-04-06','BULK CARRIER','50617')
    assert v['companyName']=='T.P co. / YANGON' and v['totalMonths']=='9 months'


def test_route_is_not_a_ditto_column():
    # Route codes ('O.G', 'W.W') are kept; a lone mark is junk and becomes null (it does not copy the row above).
    parsed={'forms':[], 'lines':[], 'tables':[{'rows':[
        ['NAME OF VESSEL','RANK','G.R.T','ROUTE'],
        ['MV ONE','A/B','35906','O.G'],
        ['MV TWO','A/B','18061','u'],
        ['MV THREE','A/B','22861','W.W']]}]}
    out=normalize(parsed)['experience']
    assert [e['vesselRoute'] for e in out]==['O.G',None,'W.W']


def test_ditto_is_only_applied_to_rank_and_company():
    # Officer and rating are not ditto columns: their OCR junk ('и い') is dropped, not copied from the row above.
    parsed={'forms':[], 'lines':[], 'tables':[{'rows':[
        ['NAME OF VESSEL','RANK','G.R.T','OWNER / MYANMAR AGENT','MIXED CREW OFFICER','RATING'],
        ['MV ONE','A/B','35906','G - with us co.','KOREAN','MYANMAR'],
        ['MV TWO','A/B','18061','So','и い','и .']]}]}
    out=normalize(parsed)['experience']
    assert (out[1]['companyName'],out[1]['officer'],out[1]['rating'])==('G - with us co.',None,None)


def test_name_first_vessel_second_line_below_belongs_to_that_vessel():
    # Name row first, then its second line (company, sign-off), then the next vessel's upper row (sign-on) and name row.
    # The second line must not move to the next vessel.
    parsed={'forms':[], 'lines':[], 'tables':[{'rows':[
        ['NAME OF VESSEL','RANK','G.R.T','SIGN ON','OWNER'],
        ['MV ONE','A/B','35906','01/01/2024',''],
        ['','','','15/05/2024','G - with us co.'],
        ['','','','20/05/2024',''],
        ['MV TWO','A/B','18061','30/09/2024','OTHER CO.']]}]}
    out=normalize(parsed)['experience']
    assert [e['vesselName'] for e in out]==['MV ONE','MV TWO']
    assert out[0]['companyName']=='G - with us co.' and out[0]['endDate']=='2024-05-15'
    assert out[1]['companyName']=='OTHER CO.'
    assert out[1]['startDate']=='2024-05-20' and out[1]['endDate']=='2024-09-30'


def test_upper_row_after_two_line_name_vessel_goes_to_next_vessel():
    # Vessel 1's name is on two lines, so the row above its vessel row has a name. The nameless row after it is
    # vessel 2's upper row (ship type, sign-on), not vessel 1's second line.
    parsed={'forms':[], 'lines':[], 'tables':[{'rows':[
        ['NAME OF VESSEL','RANK','Kind of SHIP','G.R.T','SIGN ON'],
        ['CMB VAN','A/B','BULK','','01/01/2024'],
        ['MV. MIEGHEM','','','50617','15/05/2024'],
        ['','A/B','TANKER','','01/06/2024'],
        ['MV TWO','','','22861','30/09/2024']]}]}
    out=normalize(parsed)['experience']
    assert [e['vesselName'] for e in out]==['MV. CMB VAN MIEGHEM','MV TWO']
    assert out[0]['startDate']=='2024-01-01' and out[0]['endDate']=='2024-05-15'
    assert out[1]['shipType']=='TANKER' and out[1]['startDate']=='2024-06-01' and out[1]['endDate']=='2024-09-30'


def test_group_label_vessel_does_not_claim_route_column():
    # 'VESSEL' is a group label above 'ROUTE'; the vessel name must stay in the 'NAME OF VESSEL' column.
    parsed={'forms':[], 'lines':[], 'tables':[{'rows':[
        ['NAME OF VESSEL','RANK','G.R.T','VESSEL'],
        ['','','','ROUTE'],
        ['MV ONE','A/B','35906','O.G']]}]}
    out=normalize(parsed)['experience']
    assert out[0]['vesselName']=='MV ONE' and out[0]['vesselRoute']=='O.G'


def test_upper_row_above_named_vessel_is_not_taken_as_second_line_of_previous_vessel():
    # Name-first vessel 1 with its second line, then vessel 2 has an upper row (ship type text) above its name row.
    parsed={'forms':[], 'lines':[], 'tables':[{'rows':[
        ['NAME OF VESSEL','RANK','Kind of SHIP','SIGN ON','OWNER'],
        ['MV ONE','A/B','35906','01/01/2024','G - with us co.'],
        ['','','','15/05/2024',''],
        ['','','BULK CARRIER','10/06/2024',''],
        ['MV TWO','A/B','18061','20/06/2024','OTHER CO.']]}]}
    out=normalize(parsed)['experience']
    assert [e['vesselName'] for e in out]==['MV ONE','MV TWO']
    assert out[0]['companyName']=='G - with us co.' and out[0]['endDate']=='2024-05-15'
    assert out[1]['shipType']=='BULK CARRIER'


def test_columns_labelled_only_on_second_header_line_are_mapped():
    # Group row is chosen as header (more labels); REASON / OFFICER / RATING exist only on the label row below it.
    parsed={'forms':[], 'lines':[], 'tables':[{'rows':[
        ['NAME OF VESSEL','RANK','Kind of SHIP','Type of ENG','SIGN ON','TOTAL SEA','','MIXED CREW','STATUS','OWNER'],
        ['','','G.R.T','K.W','SIGN OFF','SERVICE','REASON','OFFICER','RATING',''],
        ['MV ONE','A/B','35906','6400','01/01/2024','5 m','F.C','Myanmar','Korea','G - with us co.']]}]}
    out=normalize(parsed)['experience']
    assert out[0]['officer']=='Myanmar' and out[0]['rating']=='Korea' and out[0]['remarks']=='F.C'


def test_kw_number_wins_over_engine_type_text_on_the_other_line():
    # 'Type of ENG / K.W': the name row has the engine type, its second line has the power.
    parsed={'forms':[], 'lines':[], 'tables':[{'rows':[
        ['NAME OF VESSEL','RANK','G.R.T','Type of ENG','SIGN ON'],
        ['MV ONE','A/B','35906','2STROKE','01/01/2024'],
        ['','','','6400','15/05/2024']]}]}
    out=normalize(parsed)['experience']
    assert out[0]['kw']=='6400'


def test_reversed_layout_grt_row_is_not_taken_as_second_line():
    # Name row without GRT, GRT row below: the reversed layout, handled by _reorder_vessel_rows. The name row's
    # date is the sign-on and the GRT row's date is the sign-off.
    parsed={'forms':[], 'lines':[], 'tables':[{'rows':[
        ['NAME OF VESSEL','RANK','Kind of SHIP','G.R.T','SIGN ON'],
        ['MV ONE','A/B','BULK','','01/01/2024'],
        ['','','','35906','15/05/2024']]}]}
    out=normalize(parsed)['experience']
    assert out[0]['vesselName']=='MV ONE' and out[0]['grt']=='35906'
    assert out[0]['startDate']=='2024-01-01' and out[0]['endDate']=='2024-05-15'


def test_nameless_row_after_complete_vessel_is_upper_row_of_next_vessel():
    # Vessel 1 already has both dates, so the nameless row is vessel 2's upper row (ship type, sign-on).
    parsed={'forms':[], 'lines':[], 'tables':[{'rows':[
        ['NAME OF VESSEL','RANK','Kind of SHIP','SIGN ON','SIGN OFF'],
        ['MV ONE','A/B','BULK','01/01/2024','15/05/2024'],
        ['','','TANKER','01/06/2024',''],
        ['MV TWO','A/B','','','30/09/2024']]}]}
    out=normalize(parsed)['experience']
    assert [e['vesselName'] for e in out]==['MV ONE','MV TWO']
    assert out[0]['shipType']=='BULK' and out[1]['shipType']=='TANKER'
    assert out[1]['startDate']=='2024-06-01' and out[1]['endDate']=='2024-09-30'
