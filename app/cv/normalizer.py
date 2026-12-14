"""Conservative CV mapping using the backend rank enum."""
import re
from datetime import datetime
from difflib import SequenceMatcher
from .document_names import normalize_document_name
from .parser import parse_pages
from .ranks import RANK_VALUES, rank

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
'rankPosition':['rank','rank position','bank'], 'shipType':['kind of ship','type of ship'],  # 'bank' = OCR of RANK seen in a scan
'grt':['grt','g r t'], 'kw':['kw','k w','type of engine','type of eng'],
'vesselRoute':['vessel route','route'], 'startDate':['sign on','sign on date'],
'endDate':['sign off','sign off date'], 'totalMonths':['total sea service','total months'],
'remarks':['reason','remarks'], 'officer':['officer'], 'rating':['rating'],
'companyName':['company name','owner','myanmar agent','owner myanmar agent'], 'area':['area']}


def clean(s):
    return re.sub(r'[^a-z0-9]+',' ',str(s or '').lower()).strip()

_RELIGION_ALIASES = {
    'Buddhism': ('buddha', 'buddhist', 'y baddhiso'),
    'Christianity': ('christian', 'chrriistan', 'catholic', 'protestant', 'roman catholic'),
    'Islam': ('muslim', 'moslem'),
    'Hinduism': ('hindu',),
    'Judaism': ('jewish', 'jew'),
    'Sikhism': ('sikh',),
    'No Religion': ('none', 'no religious affiliation', 'nonreligious', 'non religious', 'atheist', 'atheism'),
    'Other': (),
}


def normalize_religion(value):
    text = clean(value)
    for label, aliases in _RELIGION_ALIASES.items():
        if text == label.lower() or text in aliases:
            return label
    if len(text) < 5 or not text.isalpha():
        return None
    scores = sorted((
        (max(SequenceMatcher(None, text, alias).ratio() for alias in (label.lower(), *aliases)), label)
        for label, aliases in _RELIGION_ALIASES.items()
        if label not in {'No Religion', 'Other'}
    ), reverse=True)
    score, label = scores[0]
    if score >= 0.84 and score - scores[1][0] >= 0.12:
        return label
    return None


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

def child_count_text(value):
    if value is None:
        return None
    text = str(value).strip()
    if not any(char.isalnum() for char in text):
        return None
    return re.sub(r'^(\d+)\.0+$', r'\1', text)


def license_number(value):
    """Collapse repeated OCR tokens or whole sequences within one license number."""
    if not value:return None
    # An OCR copy of the prefix can appear beside the complete identifier.
    text = re.sub(r'^([a-z]+\.)\s+(?:\1\s+)*(?=\1\s*\d)', '', str(value).strip(), flags=re.IGNORECASE)
    # Textract can read the handwritten D in the DKP prefix as 1, ! or (.
    text = re.sub(r'^[1!(]\s*KP(?=\s*\d)', 'DKP', text, flags=re.IGNORECASE)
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
        # The chosen row can be the group row: columns labelled only on the label row below it ('REASON', 'OFFICER',
        # 'RATING' under 'MIXED CREW / STATUS') take that label. Only a row with 2+ known labels counts as a label row.
        for k in range(header_idx+1,min(4,len(rows))):
            below={i:_column_key(h,mapping) for i,h in enumerate(rows[k])}
            if sum(bool(v) for v in below.values())<2:break
            for ix,field in below.items():
                if field and not columns.get(ix) and field not in columns.values():columns[ix]=field
        # A group label ('VESSEL' over 'ROUTE') can claim a field that a longer label already holds ('NAME OF VESSEL').
        # Keep the longer label; the other column takes its label from the header row below, if that row has one.
        for field in set(v for v in columns.values() if v):
            ixs=[ix for ix in columns if columns[ix]==field]
            if len(ixs)<2:continue
            def _label_len(ix):return max(len(str(rows[k][ix])) for k in range(min(4,len(rows))) if ix<len(rows[k]))
            keep=max(ixs,key=_label_len)
            for ix in ixs:
                if ix==keep:continue
                columns[ix]=None
                for k in range(header_idx+1,min(4,len(rows))):
                    lower=_column_key(rows[k][ix] if ix<len(rows[k]) else '',mapping)
                    if lower and lower!=field:columns[ix]=lower;break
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
        if re.fullmatch(r"'?\d{4}[.]?", record['expireDate'] or ''):
            # Ink carried over from another row can look like a standalone year.
            record['expireDate'] = None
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

def _adjacent_line_values(lines, field, value_blocks=None):
    labels = {clean(alias) for alias in PERSONAL.get(field, (field,))}
    value_blocks = lines if value_blocks is None else value_blocks
    for label in lines:
        if clean(label['text']) not in labels or not label.get('box'):
            continue
        box = label['box']
        right = box['Left'] + box['Width']
        bottom = box['Top'] + box['Height']
        candidates = []
        for line in value_blocks:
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


_YEAR_LABEL = re.compile(r'(?:(?<!\w)(?i:academic\s+year|year)|(?<=[A-Za-z])YEAR|/EAR)\s*:\s*(.*)$')


def _academic_year_from_ocr(parsed, value):
    for line in parsed['lines']:
        text = line['text']
        match = _YEAR_LABEL.search(text)
        if not match and clean(text) not in {'academic year', 'year'}:
            continue
        parts = [match.group(1).strip()] if match and match.group(1).strip() else []
        box = line.get('box')
        if box:
            right = box['Left'] + box['Width']
            bottom = box['Top'] + box['Height']
            continuations = []
            for candidate in parsed['lines']:
                other = candidate.get('box')
                if candidate['page'] != line['page'] or not other or other['Left'] < right:
                    continue
                overlap = min(bottom, other['Top'] + other['Height']) - max(box['Top'], other['Top'])
                if overlap >= min(box['Height'], other['Height']) / 2:
                    continuation = candidate['text'].strip().lstrip(':').strip()
                    if continuation:
                        continuations.append((other['Left'], other['Left'] + other['Width'], continuation))
            for left, end, continuation in sorted(continuations):
                if left >= right:
                    parts.append(continuation)
                    right = end
        combined = ' '.join(parts)
        if combined and (value is None or combined.startswith(f'{value} ')):
            return combined
    if value is None:
        for form in parsed['forms']:
            match = _YEAR_LABEL.search(form['value'])
            if match and match.group(1).strip():
                return match.group(1).strip()
    return value


HEADER_LABELS={clean(a) for aliases in EXP.values() for a in aliases}|{'route','service','sign off','sign on','type of ship','type of engine'}

def _is_header_row(e):
    """A second header line (e.g. 'ROUTE | SIGN OFF | G.R.T | K.W | SERVICE') is read as data; drop it."""
    values=[clean(v) for v in e.values() if v]
    return sum(v in HEADER_LABELS for v in values)>=2

EXP_JOIN=('remarks','officer','rating','companyName')
EXP_DITTO=('rankPosition','companyName')  # ditto logic applies only to rank and owner / myanmar agent
EXP_TEXT_CLEAN_SKIP=('rankPosition',)  # rank keeps its own ditto handling; every other column, company included, gets _latin_only
REAL_SHORT=('CC','C.C')  # real short values, never dittos ('CC' / 'C.C' = Complete Contract)

REMARK_CODE=re.compile(r'[A-Za-z](?:[.,:\s]+[A-Za-z])+')  # F.C, F:C, F C, F.C,C.C

def _clean_remark_code(value):
    """A code is single letters separated by dots, commas, colons or spaces. Colons become dots and
    spaces are dropped, so 'F:C', 'F. C' and 'F.C, C.C' become 'F.C', 'F.C' and 'F.C,C.C'."""
    v=str(value or '').strip()
    if not REMARK_CODE.fullmatch(v):return value
    return re.sub(r'\s+','',v).replace(':','.')

def _is_ditto(value, column=None):
    """A ditto mark (〃) as OCR'd: after removing spaces, 1 to 3 characters with no digits.
    A ditto means 'same as the row above', so the cell takes the previous value and the
    mark itself is never output. Values of 4+ characters are real text. In the remarks column,
    two or more Latin letters are a real code (C.C, AC), never a ditto. In the company column, OCR fragments
    of up to 4 characters (e.g. 'منا u') are dittos too."""
    s=re.sub(r'\s+','',str(value or ''))
    if column=='rankPosition':
        # Only explicit ditto marks and the observed "n -" transcription copy
        # a previous rank. Unreadable short text such as "?" must stay unknown.
        return bool(re.fullmatch(r'[\u3003"\u201c\u201d]{1,2}',s)) or s.lower()=='n-'
    if not s or re.search(r'[0-9]',s) or s.upper() in REAL_SHORT:return False
    if column=='remarks' and len(re.findall(r'[A-Za-z]',s))>=2:return False
    return 1<=len(s)<=3

def _latin_only(value):
    # OCR of handwritten marks in other scripts (e.g. 'ما') is not data: keep Latin letters, digits and common punctuation.
    if value is None:return None
    s=re.sub(r"[^A-Za-z0-9\s.,;:/&()'\-+%]",'',str(value))
    s=re.sub(r'\s+',' ',s).strip(' ,;:-/')
    return s if len(re.findall(r'[A-Za-z0-9]',s))>=2 else None  # a lone letter left from a mark ('n -') is junk too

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

# Sign dates are day-first. OCR writes '.' as ',' or drops it ('27,07,2026', '2610,2025'), so the separator is optional.
DATE_TOKEN=re.compile(r'(\d{1,2})[\s./,-]*(\d{1,2})[\s./,-]*(\d{4})')

def _sign_date(value):
    """Experience sign-on / sign-off date. Parsed only when the day, month and year form a real date; otherwise raw OCR."""
    if value is None:return None
    s=str(value).strip()
    m=DATE_TOKEN.fullmatch(s)
    if not m:return date(s)
    d,mo,y=(int(x) for x in m.groups())
    try:return datetime(y,mo,d).date().isoformat()
    except ValueError:return s

def _reorder_vessel_rows(es):
    """Some scans put the vessel name on the row above its GRT and sign-off row (the reverse of the usual
    layout). A named row with no GRT followed by a nameless row with GRT is one vessel: the named row is
    its upper row (ship type and sign-on), and the name moves to the GRT row."""
    out=[];i=0
    while i<len(es):
        r=es[i];nxt=es[i+1] if i+1<len(es) else None
        # The GRT row may have no name, or only a fragment of the name ('M.V') that spills over from the row above.
        continuation=nxt is not None and (not nxt.get('vesselName') or len(nxt['vesselName'].strip())<=4)
        if nxt and r.get('vesselName') and not r.get('grt') and continuation and nxt.get('grt'):
            out.append({**r,'vesselName':None});out.append({**nxt,'vesselName':r['vesselName']});i+=2
        # A long name written on two lines: the upper line ('CMB VAN') sits on the row with ship type and sign-on
        # but no GRT / kW / months; the lower line ('MV. MIEGHEM') is on the GRT row. Join them into one vessel.
        elif (nxt and r.get('vesselName') and nxt.get('vesselName') and nxt.get('grt') and (r.get('startDate') or r.get('endDate'))
              and not any(r.get(k) for k in ('grt','kw','totalMonths'))):
            out.append({**r,'vesselName':None});out.append({**nxt,'vesselName':_join_name(r['vesselName'],nxt['vesselName'])});i+=2
        else:
            out.append(r);i+=1
    return out

VESSEL_PREFIX=re.compile(r'^\s*(M\s*\.?\s*V\s*[.,]?)\s*',re.I)

KW_VALUE=re.compile(r'\d[\d,.]*\s*(k\s*\.?\s*w\s*\.?)?',re.I)

def _is_kw(value):
    # 'Type of ENG / K.W' shares a column: one line is the engine type ('2STROKE'), the other the power ('6400').
    return bool(value) and bool(KW_VALUE.fullmatch(str(value).strip(' :;,.-')))

def _merge_kw(current,other):
    """The power value wins over engine-type text; otherwise keep what is already there."""
    if not current:return other
    if other and _is_kw(other) and not _is_kw(current):return other
    return current

def _attach_lower_rows(es):
    """Some scans put the vessel name on the first line and the second line below it (company, route, sign-off,
    officer, rating). A nameless row right after a named vessel that has no second line yet belongs to that vessel.
    Any other nameless row is the upper row of the next vessel and is left for the upper-row logic."""
    out=[];taken=set()  # a named row is taken once it has a second line below, or an upper row above it
    for i,r in enumerate(es):
        prev=out[-1] if out else None
        nxt=es[i+1] if i+1<len(es) else None
        # A nameless row followed by a named vessel is that vessel's upper row (usual layout), even when the vessel
        # above has no upper row of its own (its name was on two lines, so the row above it had a name).
        if not r.get('vesselName') and nxt is not None and nxt.get('vesselName'):
            out.append(r);continue
        if r.get('vesselName') and prev is not None and not prev.get('vesselName'):taken.add(id(r))  # upper row above
        # Not a second line: the reversed layout (name row without GRT, GRT row below) is left to _reorder_vessel_rows,
        # and a vessel that already has both sign dates is complete, so the row belongs to the next vessel.
        second_line=(prev is not None and not (r.get('grt') and not prev.get('grt'))
                     and not (prev.get('startDate') and prev.get('endDate')))
        if not r.get('vesselName') and second_line and prev.get('vesselName') and id(prev) not in taken:
            taken.add(id(prev))
            d=r.get('startDate') or r.get('endDate')  # the shared sign column: this row holds the sign-off
            if d and not prev.get('endDate'):prev['endDate']=d
            for key,val in r.items():
                if key in ('vesselName','startDate','endDate') or not val:continue
                if key=='kw':prev['kw']=_merge_kw(prev.get('kw'),val)
                elif key in EXP_JOIN and prev.get(key) and not (key in EXP_DITTO and _is_ditto(val,key)):
                    prev[key]=(' / ' if key=='companyName' else ' ').join([prev[key],val])
                elif not prev.get(key):prev[key]=val
            continue
        out.append(r)
    return out

def _join_name(top,bottom):
    """Two name lines of one vessel; a 'MV.' prefix on either line goes to the front ('MV. CMB VAN MIEGHEM')."""
    m=VESSEL_PREFIX.match(bottom) or VESSEL_PREFIX.match(top)
    prefix=m.group(1).strip() if m else ''
    top,bottom=VESSEL_PREFIX.sub('',top).strip(),VESSEL_PREFIX.sub('',bottom).strip()
    return ' '.join(x for x in (prefix,top,bottom) if x)

def _split_sign_dates(e):
    """A scan can put sign-on and sign-off in one cell ('21.1.2016 23.6.2016'). Split it into start and end."""
    for key in ('startDate','endDate'):
        found=list(DATE_TOKEN.finditer(e.get(key) or ''))
        if len(found)==2:
            e['startDate'],e['endDate']=[_sign_date(f.group(0)) for f in found]
            return

def _personal_rank(value):
    if value and re.fullmatch(r'c\s*/\s*p\.?', value, re.IGNORECASE):
        value = 'C/O'
    return rank(value)


def _recover_rank_prefix(data, rank_text):
    for boundary in reversed(list(re.finditer(r'\s+', rank_text or ''))):
        recognized = _personal_rank(rank_text[:boundary.start()].rstrip('.,;:'))
        if not recognized:
            continue
        place = rank_text[boundary.end():].strip(' :.,;-')
        if not re.fullmatch(r"[^\W\d_]+(?:[ .'-]+[^\W\d_]+)*", place) or _personal_rank(place):
            continue
        data['rank'] = recognized
        birthplace = data['placeOfBirth']
        if not birthplace or re.fullmatch(r'\d{1,4}(?:[\s.,/-]+\d{1,4}){2}', birthplace):
            data['placeOfBirth'] = place
        return


def _recover_birthplace_rank(data):
    birthplace = data['placeOfBirth']
    if not birthplace:
        return
    # Check the longest trailing text first so full rank names win over codes.
    for boundary in re.finditer(r'\s+|(?<=[.,:;])(?=\w)', birthplace):
        place = birthplace[:boundary.start()].strip(' :.,;-')
        if not place:
            continue
        recovered = _personal_rank(birthplace[boundary.end():])
        if recovered in RANK_VALUES:
            if data['rank'] in (None, recovered):
                data['rank'] = recovered
                data['placeOfBirth'] = place
            return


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
    data['religion'] = normalize_religion(data['religion'])
    if data['academicYear'] is None:
        data['academicYear'] = next((value for key, value in pairs if key == 'year'), None)
    data['academicYear'] = _academic_year_from_ocr(parsed, data['academicYear'])
    if data['academicYear']:
        data['academicYear'] = re.sub(
            r'^([12]\d{3})\s*-\s*0\s*([12]\d{3})$', r'\1 → \2', data['academicYear'],
        )
    if data['nameOfSchool'] and data['academicYear']:
        data['nameOfSchool'] = re.sub(r'/EAR(?:\s*:.*)?$', '', data['nameOfSchool']).rstrip()
    if data['familyName'] is None and clean(data['relation']) in {'wife', 'spouse'}:
        data['familyName'] = next((value for key, value in pairs if key == 'name'), None)
    for table in parsed['tables']:
        qualifications = list(_qualification_records(table))
        licenses = [license_number(q.get('licenseNumber')) for q in qualifications]
        compact_licenses = {re.sub(r'\s+', '', value).upper() for value in licenses if value}
        for q, license_value in zip(qualifications, licenses):
            if license_value and re.fullmatch(r'KP\s*\d+', license_value, re.IGNORECASE):
                if 'D' + re.sub(r'\s+', '', license_value).upper() in compact_licenses:
                    license_value = 'DKP' + license_value[2:]
            data['qualifications'].append({'certificateNameId':None,'category':None,
              'qualificationName':normalize_document_name(q['qualificationName']),'expiration':None,
              'traningDate':date(q.get('traningDate')),'expireDate':date(q.get('expireDate')),
              'licenseNumber':license_value, 'remarks':None,
              'certificateAttachOthers':[],'fileUrl':None})
        es=[e for e in _table_records(table,EXP,3,best_header=True) if not _is_header_row(e)]
        for e in es:
            _split_ship_grt(e)
            _split_sign_dates(e)
        es=_attach_lower_rows(es)
        es=_reorder_vessel_rows(es)
        # Stacked cells: a nameless row above a vessel holds its ship type and sign-on date (the header shares
        # 'Kind of SHIP / G.R.T' and 'SIGN-ON / SIGN-OFF' columns); the vessel row holds GRT and sign-off.
        upper=None
        for e in es:
            if not e.get('vesselName'):
                upper=e;continue
            if upper:
                if upper.get('startDate') or upper.get('endDate'):
                    e['endDate']=e.get('endDate') or e.get('startDate')
                    e['startDate']=upper.get('startDate') or upper.get('endDate')
                for key in EXP_JOIN:  # handwriting spanning both lines, e.g. 'complete' / 'contract'
                    parts=[v for v in (upper.get(key),e.get(key)) if v and not (key in EXP_DITTO and _is_ditto(v,key))]
                    if parts:e[key]=(' / ' if key=='companyName' else ' ').join(parts)  # 'OWNER / MYANMAR AGENT'
                    elif upper.get(key) and not e.get(key):e[key]=upper[key]
                for key in ('rankPosition','shipType','grt','totalMonths','vesselRoute','area'):
                    if not e.get(key) and upper.get(key):e[key]=upper[key]
                e['kw']=_merge_kw(e.get('kw'),upper.get('kw'))
            upper=None
            for key in EXP_DITTO:  # a ditto takes the last real value above, skipping vessels that left the column empty
                if e.get(key) and _is_ditto(e[key],key):e[key]=next((r[key] for r in reversed(data['experience']) if r.get(key)),None)
            if e.get('remarks'):e['remarks']=_clean_remark_code(e['remarks'])
            e['rankPosition']=rank(e.get('rankPosition'))
            for key in e:  # every experience column except the ditto columns (rank, company) drops non-Latin junk
                if key not in EXP_TEXT_CLEAN_SKIP:e[key]=_latin_only(e[key])
            for key in ('startDate','endDate'):
                e[key]=_sign_date(e.get(key))  # '31. 8. 2019' and '27,07,2026' parse; invalid dates stay raw
            # Do not guess duration from OCR if unreadable.
            # Kept as the raw text ('9M', '10M 23D'): stripping to digits merged '10M 23D' into 1023.
            e['totalMonths']=re.sub(r'\s+',' ',e['totalMonths']).strip() if e.get('totalMonths') else None
            data['experience'].append({**{'companyName':None,'vesselName':None,'rankPosition':None,'startDate':None,'endDate':None,'area':None,
                'shipType':None,'kw':None,'grt':None,'remarks':None,'totalMonths':None,'officer':None,'rating':None,'vesselRoute':None},**e})
    data['passportNo'] = next(
        (q['licenseNumber'] for q in data['qualifications']
         if clean(q['qualificationName']) == 'passport' and q['licenseNumber']),
        None,
    )
    rank_text = data['rank']
    data['rank'] = _personal_rank(rank_text)
    if data['rank'] is None:
        _recover_rank_prefix(data, rank_text)
    _recover_birthplace_rank(data)
    if data['rank'] is None:
        rank_blocks = [
            block for block in [*parsed['lines'], *parsed.get('words', [])]
            if _personal_rank(block['text'].lstrip(' :-–—').strip()) in RANK_VALUES
        ]
        nearby_rank = next(_adjacent_line_values(parsed['lines'], 'rank', rank_blocks), None)
        data['rank'] = _personal_rank(nearby_rank)
    for k in ('dob',):data[k]=date(data[k])
    # A neighboring unit label can be mistaken for the value of a blank waist.
    # Require one numeric measurement; return it as a string without the unit.
    if data['waist'] is not None:
        waist_match=re.fullmatch(r'\s*(\d+(?:\.\d+)?)\s*(?:inches|inch|in|["\u2033])?\s*', str(data['waist']), re.IGNORECASE)
        data['waist']=waist_match.group(1) if waist_match else None
    for k in ('height','weight','bmi','bp'):
        if data[k] is not None:data[k]=number(data[k])
    data['noOfChild'] = child_count_text(number(data['noOfChild']))
    if data['status']:
        m=clean(data['status'])
        if m in ('married','m'):data['status']='MARRIED'
        elif m in ('single','s'):data['status']='SINGLE'
    return data

def extract(pages):
    parsed=parse_pages(pages)
    return normalize(parsed)
