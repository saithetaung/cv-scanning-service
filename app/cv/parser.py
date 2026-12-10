"""Reconstruct Textract TABLES, FORMS, and LAYOUT blocks."""
import re


def _child_text(block, lookup):
    words=[]
    seen_ids=set()
    for rel in block.get('Relationships',[]):
        if rel.get('Type')!='CHILD':continue
        for id_ in rel.get('Ids',[]):
            # References are unique within this block, not across document rows.
            if id_ in seen_ids:continue
            seen_ids.add(id_)
            item=lookup.get(id_,{})
            if item.get('BlockType')=='WORD':words.append(item.get('Text',''))
            if item.get('BlockType')=='SELECTION_ELEMENT' and item.get('SelectionStatus')=='SELECTED': words.append('X')
    return ' '.join(x for x in words if x).strip()

def parse_pages(pages):
    tables=[]; forms=[]; lines=[]; words=[]; layouts=[]
    for page_num,response in pages:
        blocks=response.get('Blocks',[])
        lookup={b['Id']:b for b in blocks if 'Id' in b}
        for b in blocks:
            typ=b.get('BlockType')
            if typ=='LINE':
                box=b.get('Geometry',{}).get('BoundingBox',{})
                lines.append({'page':page_num,'text':b.get('Text',''),'top':box.get('Top',0),'box':box})
            elif typ=='WORD':
                box=b.get('Geometry',{}).get('BoundingBox',{})
                words.append({'page':page_num,'text':b.get('Text',''),'box':box})
            elif typ.startswith('LAYOUT_') if isinstance(typ,str) else False:
                layouts.append({'page':page_num,'type':typ,'text':_child_text(b,lookup)})
            elif typ=='KEY_VALUE_SET' and 'KEY' in b.get('EntityTypes',[]):
                key=_child_text(b,lookup);val=''
                for rel in b.get('Relationships',[]):
                    if rel['Type']=='VALUE':val=' '.join(_child_text(lookup.get(i,{}),lookup) for i in rel.get('Ids',[])).strip()
                if key:forms.append({'page':page_num,'key':key,'value':val})
            elif typ=='TABLE':
                cells=[]
                for rel in b.get('Relationships',[]):
                    if rel['Type']=='CHILD':
                        for id_ in rel.get('Ids',[]):
                            cell=lookup.get(id_,{})
                            if cell.get('BlockType')=='CELL':
                                cells.append((cell.get('RowIndex',1),cell.get('ColumnIndex',1),_child_text(cell,lookup)))
                if cells:
                    rows=[['' for _ in range(max(c for _,c,_ in cells))] for __ in range(max(r for r,_,_ in cells))]
                    for r,c,v in cells:rows[r-1][c-1]=v
                    tables.append({'page':page_num,'rows':rows})
    return {'forms':forms,'tables':tables,'lines':sorted(lines,key=lambda x:(x['page'],x['top'])),'words':words,'layout':layouts}
