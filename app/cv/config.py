"""CV-only settings; intentionally does not import the certificate stack."""
from dataclasses import dataclass
from pathlib import Path
import os
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / '.env', override=False)

@dataclass
class Settings:
    data_dir: Path = Path(os.getenv('CV_DATA_DIR', './cv_data')).resolve()
    region: str = os.getenv('CV_AWS_REGION', 'ap-northeast-2')
    max_files: int = int(os.getenv('CV_MAX_FILES', '20'))
    max_file_mb: int = int(os.getenv('CV_MAX_FILE_MB', '15'))
    max_pages: int = int(os.getenv('CV_MAX_PAGES', '5'))
    concurrency: int = int(os.getenv('CV_WORKERS', '3'))
    textract_tps: float = float(os.getenv('CV_TEXTRACT_TPS', '1'))
    retention_hours: int = int(os.getenv('CV_RETENTION_HOURS', '72'))
    allowed_origins: tuple[str,...] = tuple(s.strip() for s in os.getenv('CV_ALLOWED_ORIGINS','http://localhost:5173').split(',') if s.strip())
    allowed_origin_regex: str | None = os.getenv('CV_ALLOWED_ORIGIN_REGEX') or None

    @property
    def db_path(self): return self.data_dir / 'cv_queue.sqlite3'

settings = Settings()
