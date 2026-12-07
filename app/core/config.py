from pathlib import Path
from typing import Dict, Any, List
import yaml
from pydantic import BaseModel, Field

class ProjectConfig(BaseModel):
    name: str
    version: str
    description: str

class ResearchConfig(BaseModel):
    primary_universe: str
    sample_start_date: str
    sample_end_date: str
    primary_horizon: str
    secondary_horizons: List[str]
    primary_benchmark: str
    secondary_benchmark: str
    risk_free_rate_annual: float

class DataConfig(BaseModel):
    database_path: str
    genuine_database_path: str = "data/processed/research_bank_genuine.duckdb"
    parquet_output_path: str
    genuine_parquet_output_path: str = "data/processed/research_observations_genuine.parquet"
    raw_dir: str
    interim_dir: str
    processed_dir: str
    metadata_dir: str

class EconometricsConfig(BaseModel):
    significance_levels: List[float]
    vif_threshold: float
    winsorize_limits: List[float]
    multiple_testing_method: str

class PortfolioConfig(BaseModel):
    quantiles: int
    rebalance_frequency: str
    holding_horizons: List[str]
    transaction_cost_bps: float

class AppSettings(BaseModel):
    project: ProjectConfig
    research: ResearchConfig
    data: DataConfig
    econometrics: EconometricsConfig
    portfolio: PortfolioConfig
    variables: Dict[str, Any] = Field(default_factory=dict)
    horizons: List[Dict[str, Any]] = Field(default_factory=list)
    sources: Dict[str, Any] = Field(default_factory=dict)

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent


def load_yaml(file_path: Path) -> Dict[str, Any]:
    if not file_path.exists():
        return {}
    with open(file_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}

def get_settings(config_dir: Path = Path("config")) -> AppSettings:
    if not config_dir.is_absolute() and not config_dir.exists():
        candidate = _REPO_ROOT / config_dir
        if candidate.exists():
            config_dir = candidate
    settings_data = load_yaml(config_dir / "settings.yaml")
    variables_data = load_yaml(config_dir / "variables.yaml")
    horizons_data = load_yaml(config_dir / "horizons.yaml")
    sources_data = load_yaml(config_dir / "sources.yaml")
    
    settings_data["variables"] = variables_data
    settings_data["horizons"] = horizons_data.get("horizons", [])
    settings_data["sources"] = sources_data.get("providers", {})
    
    return AppSettings(**settings_data)
