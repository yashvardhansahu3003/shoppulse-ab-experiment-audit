from dataclasses import dataclass
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_DIR = DATA_DIR / "raw"
SQL_DIR = PROJECT_ROOT / "sql"
OUTPUT_DIR = PROJECT_ROOT / "outputs"
REPORTS_DIR = PROJECT_ROOT / "reports"
CHARTS_DIR = REPORTS_DIR / "charts"
DOCS_DIR = PROJECT_ROOT / "docs"
DB_PATH = DATA_DIR / "shoppulse.db"


@dataclass(frozen=True)
class ExperimentConfig:
    experiment_id: str = "exp_2026_11_express_checkout"
    experiment_name: str = "Express Checkout Drawer v1 vs. Standard Checkout"
    start_date: str = "2026-11-02 00:00:00"
    end_date: str = "2026-11-22 23:59:59"
    expected_control_share: float = 0.50
    expected_treatment_share: float = 0.50
    alpha: float = 0.05
    srm_alpha: float = 0.01
    target_power: float = 0.80
    target_relative_mde: float = 0.055  # 5.5% relative lift threshold
    bootstrap_iterations: int = 2000
    random_seed: int = 20261104
    base_clean_target_sessions: int = 291800


DEFAULT_CONFIG = ExperimentConfig()
