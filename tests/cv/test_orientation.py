import fitz
from app.cv import service
from app.cv.pdf_processor import page_image


def _sideways(n_lines=3, down=True):
    # Hand-built Textract-like blocks: each LINE has two WORD children stacked vertically (down) or bottom-up.
    blocks=[]
    for i in range(n_lines):
        w1,w2=f'w{i}a',f'w{i}b'
        t1,t2=(0.1,0.3) if down else (0.3,0.1)
        blocks.append({'Id':f'L{i}','BlockType':'LINE','Relationships':[{'Type':'CHILD','Ids':[w1,w2]}]})
        blocks.append({'Id':w1,'BlockType':'WORD','Geometry':{'BoundingBox':{'Left':0.5,'Top':t1,'Width':0.01,'Height':0.05}}})
        blocks.append({'Id':w2,'BlockType':'WORD','Geometry':{'BoundingBox':{'Left':0.5,'Top':t2,'Width':0.01,'Height':0.05}}})
    return {'Blocks':blocks}


def _horizontal(n_lines=3):
    blocks=[]
    for i in range(n_lines):
        w1,w2=f'w{i}a',f'w{i}b'
        blocks.append({'Id':f'L{i}','BlockType':'LINE','Relationships':[{'Type':'CHILD','Ids':[w1,w2]}]})
        blocks.append({'Id':w1,'BlockType':'WORD','Geometry':{'BoundingBox':{'Left':0.1,'Top':0.2,'Width':0.05,'Height':0.01}}})
        blocks.append({'Id':w2,'BlockType':'WORD','Geometry':{'BoundingBox':{'Left':0.3,'Top':0.2,'Width':0.05,'Height':0.01}}})
    return {'Blocks':blocks}


def test_quarter_turn_detects_text_running_down_as_counter_clockwise_fix():
    assert service.quarter_turn(_sideways(down=True)) == -90


def test_quarter_turn_detects_text_running_up_as_clockwise_fix():
    assert service.quarter_turn(_sideways(down=False)) == 90


def test_quarter_turn_leaves_upright_text_alone():
    assert service.quarter_turn(_horizontal()) == 0


def test_quarter_turn_needs_several_lines_before_deciding():
    assert service.quarter_turn(_sideways(n_lines=2)) == 0


def _marker_pdf(tmp_path):
    doc=fitz.open()
    page=doc.new_page(width=300,height=200)
    page.draw_rect(fitz.Rect(0,0,40,20),color=None,fill=(0,0,0))  # dark marker in the top-left corner
    path=tmp_path/'marker.pdf'
    doc.save(path); doc.close()
    return path


def test_page_image_turn_counter_clockwise_moves_top_left_to_bottom_left(tmp_path):
    path=_marker_pdf(tmp_path)
    pix=fitz.Pixmap(page_image(path,1,-90))
    assert pix.width<pix.height  # page is now portrait
    def dark(x,y): return pix.pixel(x,y)[0]<128
    assert dark(5,pix.height-5)  # bottom-left
    assert not dark(5,5) and not dark(pix.width-5,5)


def test_page_image_without_turn_keeps_top_left_marker(tmp_path):
    path=_marker_pdf(tmp_path)
    pix=fitz.Pixmap(page_image(path,1))
    assert pix.width>pix.height
    assert pix.pixel(5,5)[0]<128


def test_process_reruns_sideways_page_with_turn(tmp_path, monkeypatch):
    path=_marker_pdf(tmp_path)
    monkeypatch.setattr(service,'file_path',lambda b,d: path)
    monkeypatch.setattr(service,'save_json',lambda b,d,r: None)
    calls=[]
    def fake_analyze(image, client=None):
        calls.append(image)
        return _sideways() if len(calls)==1 else {'Blocks':[]}
    monkeypatch.setattr(service,'analyze',fake_analyze)
    result=service.process('b','d')
    assert len(calls)==2
    assert calls[0]!=calls[1]  # second call got the turned image
    assert result['pages_processed']==1


def test_process_upright_page_costs_one_call(tmp_path, monkeypatch):
    path=_marker_pdf(tmp_path)
    monkeypatch.setattr(service,'file_path',lambda b,d: path)
    monkeypatch.setattr(service,'save_json',lambda b,d,r: None)
    calls=[]
    def fake_analyze(image, client=None):
        calls.append(image)
        return _horizontal()
    monkeypatch.setattr(service,'analyze',fake_analyze)
    service.process('b','d')
    assert len(calls)==1
