import pytest

from app.cv.normalizer import rank,normalize,_is_ditto
from app.cv.parser import parse_pages

def test_rank_mapping():
    assert rank('WPR')=='WIPPER'
    assert rank('WIPR')=='WIPPER'
    assert rank('possibly nonsense')=='possibly nonsense'

def test_forms_extraction():
    parsed={'forms':[{'key':'Full Name','value':'Aung Aung'}], 'tables':[], 'lines':[]}
    result=normalize(parsed)
    assert result['crewName']=='Aung Aung'
    assert result['vesselId'] is None
    assert result['qualifications']==[]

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
    assert normalize(parsed)['religion'] == 'Buddhist'
    parsed['forms'].append({'key': 'RELIGION :', 'value': 'Hindu'})
    assert normalize(parsed)['religion'] == 'Hindu'
    assert normalize(parse_pages([(1, {'Blocks': blocks[:2]})]))['religion'] is None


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
    assert out['rankPosition']=='WIPPER'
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
    for e in out[1:3]:
        assert (e['remarks'],e['officer'],e['rating'])==('complete contract','CHINESE','MYANMAR')
    assert (out[3]['remarks'],out[3]['officer'])==('CC','KOREAN')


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


def test_ditto_rule_is_two_characters_except_short_text_columns():
    # Length only: up to two characters is a ditto, anything longer is a real value.
    for v in ['MYANMAR','ABCD','','CC']: assert not _is_ditto(v)
    for v in ['и い','и .','n -','h .','٠','い','〃','--','u']: assert _is_ditto(v)
    # Digits are never dittos, whatever the length.
    assert not _is_ditto('12') and not _is_ditto('1A')
    # Short-text columns allow fragments up to four characters.
    assert _is_ditto('so So',True) and not _is_ditto('ABCDE',True)


def test_short_company_fragments_are_dittos_of_row_above():
    parsed={'forms':[], 'lines':[], 'tables':[{'rows':[
        ['NAME OF VESSEL','RANK','G.R.T','OWNER / MYANMAR AGENT'],
        ['MV ONE','A/B','35906','G - with us co.'],
        ['MV TWO','A/B','18061','so So'],
        ['MV THREE','A/B','33126','Se'],
        ['MV FOUR','A/B','22861','u']]}]}
    out=normalize(parsed)['experience']
    assert [e['companyName'] for e in out]==['G - with us co.']*4


def test_short_fragments_are_dittos_in_officer_and_rating_too():
    parsed={'forms':[], 'lines':[], 'tables':[{'rows':[
        ['NAME OF VESSEL','RANK','G.R.T','OWNER / MYANMAR AGENT','MIXED CREW OFFICER','RATING'],
        ['MV ONE','A/B','35906','G - with us co.','KOREAN','MYANMAR'],
        ['MV TWO','A/B','18061','so So','и い','и .']]}]}
    out=normalize(parsed)['experience']
    assert (out[1]['companyName'],out[1]['officer'],out[1]['rating'])==('G - with us co.','KOREAN','MYANMAR')
