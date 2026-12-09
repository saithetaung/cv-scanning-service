"""Process one queued PDF; job worker owns status changes."""
import logging
from .pdf_processor import page_images,page_image
from .storage import file_path,save_json
from .normalizer import extract
from .textract import analyze

log=logging.getLogger('cv.worker')

def quarter_turn(response):
    # Words on a sideways page run vertically. Returns the turn that makes the text horizontal, or 0.
    blocks=response.get('Blocks',[])
    words={b['Id']:b['Geometry']['BoundingBox'] for b in blocks if b.get('BlockType')=='WORD'}
    down=up=0
    for block in blocks:
        if block.get('BlockType')!='LINE':continue
        ids=[i for r in block.get('Relationships',[]) if r.get('Type')=='CHILD' for i in r.get('Ids',[])]
        ordered=[words[i] for i in ids if i in words]
        if len(ordered)<2:continue
        a,z=ordered[0],ordered[-1]
        dy,dx=z['Top']-a['Top'],z['Left']-a['Left']
        if abs(dy)<=abs(dx):continue
        if dy>0:down+=1
        else:up+=1
    if down+up<3:return 0
    if down>2*up:return -90   # text runs top-to-bottom: page was turned clockwise
    if up>2*down:return 90    # text runs bottom-to-top: page was turned counter-clockwise
    return 0

def process(batch_id,document_id):
    path=file_path(batch_id,document_id)
    pages=[]
    for page_num,image in page_images(path):
        response=analyze(image)
        turn=quarter_turn(response)
        if turn:
            log.info('page %s is sideways, re-running with turn %s',page_num,turn)
            response=analyze(page_image(path,page_num,turn))
        pages.append((page_num,response))
    normalized=extract(pages)
    result={'batch_id':batch_id,'document_id':document_id,'status':'COMPLETED',
            'pages_processed':len(pages),'extractedData':normalized}
    save_json(batch_id,document_id,result)
    return result
