"""Process one queued PDF; job worker owns status changes."""
import logging
from .pdf_processor import page_images
from .storage import file_path,save_json
from .normalizer import extract
from .textract import analyze

log=logging.getLogger('cv.worker')

def process(batch_id,document_id):
    pages=[]
    for page_num,image in page_images(file_path(batch_id,document_id)):
        response=analyze(image)
        pages.append((page_num,response))
    normalized=extract(pages)
    result={'batch_id':batch_id,'document_id':document_id,'status':'COMPLETED',
            'pages_processed':len(pages),'extractedData':normalized}
    save_json(batch_id,document_id,result)
    return result
