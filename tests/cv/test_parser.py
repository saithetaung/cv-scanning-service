from app.cv.normalizer import rank,normalize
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

def test_qualification_table():
    parsed={'forms':[], 'lines':[], 'tables':[{'rows':[
        ['NAME OF DOCUMENT','NO.','DATE OF ISSUE','DATE OF EXPIRY'],
        ['Passport','AB123','01/02/2025','01/02/2030']]}]}
    out=normalize(parsed)['qualifications'][0]
    assert out['qualificationName']=='Passport'
    assert out['traningDate']=='2025-02-01'
    assert out['expireDate']=='2030-02-01'
    assert out['licenseNumber']=='AB123'

def test_sea_service_table():
    parsed={'forms':[], 'lines':[], 'tables':[{'rows':[
        ['NAME OF VESSEL','RANK','KIND OF SHIP','GRT','SIGN ON','SIGN OFF'],
        ['MV HANTHAR','WPR','Bulk','6522','01/01/2024','30/05/2024']]}]}
    out=normalize(parsed)['experience'][0]
    assert out['rankPosition']=='WIPPER'
    assert out['vesselName']=='MV HANTHAR'
    assert out['startDate']=='2024-01-01'
