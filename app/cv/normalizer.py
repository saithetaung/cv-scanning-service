"""Conservative non-LLM CV field mapping. Unknown labels and OCR text are preserved."""
import re
from difflib import SequenceMatcher
from datetime import datetime
from .parser import parse_pages

# IMPORTANT: Replace backend enum list with authoritative values before production.
RANK_ALIASES={'WPR':'WIPPER','WIPR':'WIPPER','WIPER':'WIPPER','WIPPER':'WIPPER',
'BOSUN':'BOATSWAIN','BSN':'BOATSWAIN','C/O':'CHIEF OFFICER','2/O':'SECOND OFFICER'}
RANK_VALUES=['WIPER','BOATSWAIN','FITTER','ABLE SEAFARER','CHIEF OFFICER','SECOND OFFICER','THIRD OFFICER','MASTER','CHIEF ENGINEER','SECOND ENGINEER','THIRD ENGINEER','OILER','MESSMAN','COOK']

PERSONAL={
'companyCode':['company code'], 'phoneNumber':['contact tel','telephone','mobile','phone'],
'crewName':['full name','crew name','name of seafarer','name of crew'],
'rank':['rank','position'],
'dob':['date of birth','dob'], 'placeOfBirth':['place of birth'], 'religion':['religion'],
'status':['married or single','marital status','married/single'],
'presentAddress':['present address','address'], 'height':['height','inch height','height in inches','height inch','height inches'],
'waist':['waist'],'weight':['weight','inch weight','inch weigth','weigth'],'noOfChild':['no of children','number of children'],
'clothesSize':['clothes size','cloth size'],'shoeSize':['shoes size','shoe size'],
'bmi':['bmi','b m i'],'bp':['blood pressure','bp'],
'nameOfSchool':['name of school','school name'],
'nameOfUniversity':['name of university','university'],
'course':['course'], 'academicYear':['academic year'],
'familyName':['next of kin','name','kin name','wife name',"wife's name",'name of wife','spouse name',"spouse's name"],
'relation':['relationship :','relation'],
'familyPhoneNumber':['next of kin phone','family telephone','family contact']}

FIELDS=['companyCode','phoneNumber','vesselId','crewName','imageUrl','passportNo','rank','dob',
'placeOfBirth','religion','status','presentAddress','height','waist','weight','noOfChild','clothesSize',
'shoeSize','bmi','bp','nameOfSchool','nameOfUniversity','course','academicYear','familyName',
'relation','familyPhoneNumber']

QUAL={'qualificationName':['name of document','document name','certificate name','name of certificate'],
'licenseNumber':['no','number','doc no','document no','certificate no'],
'traningDate':['date of issue','issue date','issued date'],
'expireDate':['date of expiry','date of expire','expiry date','expire date']}
EXP={'vesselName':['name of vessel','vessel name','vessel'],
'rankPosition':['rank','rank position'], 'shipType':['kind of ship','type of ship'],
'grt':['grt','g r t'], 'kw':['kw','k w','type of engine','type of eng'],
'vesselRoute':['vessel route','route'], 'startDate':['sign on','sign on date'],
'endDate':['sign off','sign off date'], 'totalMonths':['total sea service','total months'],
'remarks':['reason','remarks'], 'officer':['officer'], 'rating':['rating'],
'companyName':['company name','owner','myanmar agent','owner myanmar agent'], 'area':['area']}


def clean(s):
    return re.sub(r'[^a-z0-9]+',' ',str(s or '').lower()).strip()

def rank(value):
    if not value:return None
    raw=str(value).strip();norm=raw.upper().strip()
    if norm in RANK_ALIASES:return RANK_ALIASES[norm]
    if norm in RANK_VALUES:return norm
    scores=sorted(((SequenceMatcher(None,clean(norm),clean(v)).ratio(),v) for v in RANK_VALUES),reverse=True)
    if scores and scores[0][0]>=0.95 and (len(scores)==1 or scores[0][0]-scores[1][0]>=0.12):return scores[0][1]
    return raw

def date(value):
    if value is None:return None
    s=str(value).strip()
    if not s:return None
    for fmt in ('%Y-%m-%d','%d/%m/%Y','%d-%m-%Y','%d.%m.%Y','%d/%m/%y','%d-%m-%y'):
        try:return datetime.strptime(s,fmt).date().isoformat()
        except ValueError:pass
    return s  # user requested raw OCR if normalization is uncertain

def number(value):
    if not value:return None
    text=re.sub(r'[^\d.]','',str(value))
    try:return float(text) if text else str(value)
    except ValueError:return str(value)

def license_number(value):
    """Collapse repeated OCR tokens or whole sequences within one license number."""
    if not value:return None
    # An OCR copy of the prefix can appear beside the complete identifier.
    text = re.sub(r'^([a-z]+\.)\s+(?:\1\s+)*(?=\1\s*\d)', '', str(value).strip(), flags=re.IGNORECASE)
    tokens=text.split()
    # Handle interleaved OCR copies such as DKPO DKPO 59123 59123.
    tokens=[token for ix,token in enumerate(tokens)
            if ix == 0 or token != tokens[ix-1]]
    # Handle whole copies such as DKPO 59123 DKPO 59123.
    for size in range(1,len(tokens)//2+1):
        if len(tokens)%size == 0 and tokens == tokens[:size]*(len(tokens)//size):
            tokens=tokens[:size]
            break
    return ' '.join(tokens) or None


def _column_key(header, mapping):
    h=clean(header)
    if not h:return None
    for field,aliases in mapping.items():
        if h in [clean(a) for a in aliases]:return field
    # tolerate OCR abbreviations, but avoid 'no' matching unrelated columns
    for field,aliases in mapping.items():
        if any(len(clean(a))>=5 and (clean(a) in h or h in clean(a) and len(h)>=5) for a in aliases):return field
    return None

def _table_records(table,mapping,min_cols=2,best_header=False,*,keep_empty_rows=False):
    rows=table['rows'];out=[];found=[]
    for header_idx in range(min(4,len(rows))):
        columns={i:_column_key(h,mapping) for i,h in enumerate(rows[header_idx])}
        recognized=sum(bool(v) for v in columns.values())
        if recognized>=min_cols:found.append((recognized,header_idx,columns))
        if found and not best_header:break
    if not found:return []
    # Multi-line headers: a group row ('Kind of SHIP', 'VESSEL') can precede the real column labels; take the richest row.
    _,header_idx,columns=max(found,key=lambda f:f[0]) if best_header else found[0]
    if best_header:
        # A column whose label is OCR-garbled on the main header row (e.g. 'BIGN OFF') keeps the label above it ('SIGN ON').
        for ix in columns:
            for k in range(header_idx-1,-1,-1):
                if columns[ix]:break
                label=rows[k][ix] if ix<len(rows[k]) else ''
                columns[ix]=_column_key(label,mapping)
    for row in rows[header_idx+1:]:
        obj={field:None for field in mapping}
        for ix,field in columns.items():
            if field and ix<len(row) and row[ix].strip():obj[field]=row[ix].strip()
        if keep_empty_rows or any(obj.values()) and not all(clean(v) in ('', 'no', 'date of issue') for v in obj.values()):out.append(obj)
    return out

def _plausible_qualification_value(field, value):
    if not value:
        return False
    if field == 'licenseNumber':
        return sum(char.isalnum() for char in value) >= 4
    # Validate the shape without correcting OCR month names such as "Jam".
    return bool(re.fullmatch(
        r"(?:\d{1,2}[./\s-]+(?:\d{1,2}|[a-z]{3,9})[./\s-]+\d{2,4}"
        r"|\d{4}[./\s-]+\d{1,2}[./\s-]+\d{1,2}|\d{6,8})",
        value.lstrip("'"), re.IGNORECASE,
    ))


def _qualification_records(table):
    fields = ('licenseNumber', 'traningDate', 'expireDate')
    standalone_marks = {'in', 'a', '11.', ','}
    previous = {}
    for record in _table_records(table, QUAL, 2, keep_empty_rows=True):
        if not record['qualificationName']:
            previous = {}
            continue
        explicit_marks = set()
        possible_marks = set()
        for field in fields:
            value = record[field]
            marker = re.sub(r'\s+', '', value or '').lstrip("'")
            if re.fullmatch(r'[။"“”〃*]{1,2}', marker):
                explicit_marks.add(field)
            elif _plausible_qualification_value(field, previous.get(field)):
                if marker.lower() in standalone_marks:
                    explicit_marks.add(field)
                elif (marker and len(marker) <= 3
                      and not _plausible_qualification_value(field, value)):
                    possible_marks.add(field)

        # Unfamiliar fragments need another ditto signal on the same row.
        inherited = explicit_marks | possible_marks if len(explicit_marks | possible_marks) >= 2 else explicit_marks
        for field in inherited:
            record[field] = previous.get(field)
        previous = record
        yield record


def _kv_pairs(parsed):
    pairs=[(clean(f['key']),f['value'].strip()) for f in parsed['forms'] if f['value'].strip()]
    # Lines fallback: labels followed by colon, only for recognizable labels.
    for line in parsed['lines']:
        text=line['text']
        if ':' in text:
            k,v=text.split(':',1)
            if v.strip():pairs.append((clean(k),v.strip()))
    return pairs

def _adjacent_line_values(lines, field):
    labels = {clean(alias) for alias in PERSONAL[field]}
    for label in lines:
        if clean(label['text']) not in labels or not label.get('box'):
            continue
        box = label['box']
        right = box['Left'] + box['Width']
        bottom = box['Top'] + box['Height']
        candidates = []
        for line in lines:
            value_box = line.get('box')
            if line['page'] != label['page'] or not value_box:
                continue
            gap = value_box['Left'] - right
            overlap = min(bottom, value_box['Top'] + value_box['Height']) - max(box['Top'], value_box['Top'])
            if 0 <= gap <= 0.12 and overlap >= min(box['Height'], value_box['Height']) / 2:
                value = line['text'].lstrip(' :-–—').strip()
                if value:
                    candidates.append((gap, value))
        if candidates:
            yield min(candidates)[1]


def _relationship_from_lines(lines):
    for value in _adjacent_line_values(lines, 'relation'):
        normalized = clean(value)
        # Observed Textract transcription of handwritten "wife" in this field.
        if normalized == 'drivife':
            return 'wife'
        if normalized in {'wife', 'husband', 'spouse', 'mother', 'father', 'sister', 'brother', 'son', 'daughter'}:
            return value
    return None


HEADER_LABELS={clean(a) for aliases in EXP.values() for a in aliases}|{'route','service','sign off','sign on','type of ship','type of engine'}

def _is_header_row(e):
    """A second header line (e.g. 'ROUTE | SIGN OFF | G.R.T | K.W | SERVICE') is read as data; drop it."""
    values=[clean(v) for v in e.values() if v]
    return sum(v in HEADER_LABELS for v in values)>=2

EXP_JOIN=('remarks','officer','rating','companyName')
EXP_DITTO=('companyName','remarks','officer','rating')
SHORT_DITTO=('companyName','officer','rating')  # columns where short OCR fragments are dittos
REAL_SHORT=('CC',)  # real two-letter values, never dittos ('CC' = Complete Contract)

def _is_ditto(value, short_text=False):
    """Handwritten ditto (〃) as OCR'd, judged by length alone: after removing spaces, a value of
    two characters or fewer is a ditto (4 or fewer in short-text columns, SHORT_DITTO). Values
    containing a digit are never dittos."""
    s=re.sub(r'\s+','',str(value or ''))
    if not s or re.search(r'[0-9]',s) or s.upper() in REAL_SHORT:return False
    return len(s)<=(4 if short_text else 2)

def _split_ship_grt(e):
    """Merged 'Kind of Ship' / 'GRT' cell: the number is GRT, the text is the ship type. Textract may place the pair in either column."""
    s=e.get('shipType')
    if s and not e.get('grt'):
        nums=re.findall(r'\d[\d,.]*',s)
        if nums:
            e['grt']=nums[0]
            e['shipType']=re.sub(r'\s+',' ',re.sub(r'\d[\d,.]*','',s)).strip(' ,;:-/') or None
    g=e.get('grt')
    if g and re.search(r'[A-Za-z]',g):
        nums=re.findall(r'\d[\d,.]*',g)
        text=re.sub(r'\s+',' ',re.sub(r'\d[\d,.]*','',g)).strip(' ,;:-/')
        if not e.get('shipType'):e['shipType']=text or None
        e['grt']=nums[0] if nums else None

def normalize(parsed):
    data={field:None for field in FIELDS};data['qualifications']=[];data['experience']=[]
    pairs=_kv_pairs(parsed)
    for field,aliases in PERSONAL.items():
        for key,val in pairs:
            if key in [clean(a) for a in aliases]:
                data[field]=val;break
    if data['relation'] is None:
        data['relation'] = _relationship_from_lines(parsed['lines'])
    if data['religion'] is None:
        data['religion'] = next(_adjacent_line_values(parsed['lines'], 'religion'), None)
    if data['familyName'] is None and clean(data['relation']) in {'wife', 'spouse'}:
        data['familyName'] = next((value for key, value in pairs if key == 'name'), None)
    for table in parsed['tables']:
        for q in _qualification_records(table):
            data['qualifications'].append({'certificateNameId':None,'category':None,
              'qualificationName':q['qualificationName'],'expiration':None,
              'traningDate':date(q.get('traningDate')),'expireDate':date(q.get('expireDate')),
              'licenseNumber':license_number(q.get('licenseNumber')), 'remarks':None,
              'certificateAttachOthers':[],'fileUrl':None})
        es=_table_records(table,EXP,3,best_header=True)
        # Stacked cells: a nameless row above a vessel holds its ship type and sign-on date (the header shares
        # 'Kind of SHIP / G.R.T' and 'SIGN-ON / SIGN-OFF' columns); the vessel row holds GRT and sign-off.
        upper=None
        for e in es:
            if _is_header_row(e):continue
            _split_ship_grt(e)
            if not e.get('vesselName'):
                upper=e;continue
            if upper:
                if upper.get('startDate') or upper.get('endDate'):
                    e['endDate']=e.get('endDate') or e.get('startDate')
                    e['startDate']=upper.get('startDate') or upper.get('endDate')
                for key in EXP_JOIN:  # handwriting spanning both lines, e.g. 'complete' / 'contract'
                    parts=[v for v in (upper.get(key),e.get(key)) if v and not _is_ditto(v,key in SHORT_DITTO)]
                    if parts:e[key]=(' / ' if key=='companyName' else ' ').join(parts)  # 'OWNER / MYANMAR AGENT'
                    elif upper.get(key) and not e.get(key):e[key]=upper[key]
                for key in ('rankPosition','shipType','kw','grt','totalMonths','vesselRoute','area'):
                    if not e.get(key) and upper.get(key):e[key]=upper[key]
            upper=None
            prev=data['experience'][-1] if data['experience'] else {}
            for key in EXP_DITTO:
                if e.get(key) and _is_ditto(e[key],key in SHORT_DITTO):e[key]=prev.get(key)
            e['rankPosition']=rank(e.get('rankPosition'))
            for key in ('startDate','endDate'):e[key]=date(e.get(key))
            # Do not guess duration from OCR if unreadable.
            e['totalMonths']=number(e.get('totalMonths')) if e.get('totalMonths') else None
            data['experience'].append({**{'companyName':None,'vesselName':None,'rankPosition':None,'startDate':None,'endDate':None,'area':None,
                'shipType':None,'kw':None,'grt':None,'remarks':None,'totalMonths':None,'officer':None,'rating':None,'vesselRoute':None},**e})
    data['passportNo'] = next(
        (q['licenseNumber'] for q in data['qualifications']
         if clean(q['qualificationName']) == 'passport' and q['licenseNumber']),
        None,
    )
    data['rank']=rank(data['rank'])
    for k in ('dob',):data[k]=date(data[k])
    # A neighboring unit label can be mistaken for the value of a blank waist.
    # Require one numeric measurement; return it as a string without the unit.
    if data['waist'] is not None:
        waist_match=re.fullmatch(r'\s*(\d+(?:\.\d+)?)\s*(?:inches|inch|in|["\u2033])?\s*', str(data['waist']), re.IGNORECASE)
        data['waist']=waist_match.group(1) if waist_match else None
    for k in ('height','weight','bmi','bp','noOfChild'):
        if data[k] is not None:data[k]=number(data[k])
    if data['status']:
        m=clean(data['status'])
        if m in ('married','m'):data['status']='MARRIED'
        elif m in ('single','s'):data['status']='SINGLE'
    return data

def extract(pages):
    parsed=parse_pages(pages)
    return normalize(parsed)
