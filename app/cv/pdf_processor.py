"""Render PDF pages as JPEGs for Textract synchronous byte API."""
from pathlib import Path
import fitz
from .config import settings


def page_count(path: Path) -> int:
    with fitz.open(path) as doc:
        if doc.needs_pass: raise ValueError('Password protected PDFs are not supported')
        count=len(doc)
        if not 1<=count<=settings.max_pages: raise ValueError(f'PDF must contain 1 to {settings.max_pages} pages')
        return count


def page_images(path: Path):
    with fitz.open(path) as doc:
        if doc.needs_pass:raise ValueError('Password protected PDFs are not supported')
        if not 1<=len(doc)<=settings.max_pages:raise ValueError('Invalid page count')
        for ix,page in enumerate(doc):
            # At 1.5x, 2 pages are usually well within the 5MB bytes limit.
            # Reduce rendering scale for oversized pages rather than truncating.
            for scale in (1.7,1.3,1.0):
                image=page.get_pixmap(matrix=fitz.Matrix(scale,scale),colorspace=fitz.csRGB,alpha=False).tobytes('jpeg',jpg_quality=82)
                if len(image)<=4_800_000:break
            else: raise ValueError('Page too large for Textract synchronous bytes')
            yield ix+1,image
