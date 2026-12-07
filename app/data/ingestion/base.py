from abc import ABC, abstractmethod
from typing import Dict, Any
import pandas as pd

class BaseDataProvider(ABC):
    """Abstract base class for all data providers."""
    
    @abstractmethod
    def fetch(self, **kwargs) -> pd.DataFrame:
        """Fetches raw data payload."""
        pass

    @abstractmethod
    def validate(self, df: pd.DataFrame) -> bool:
        """Validates schema and non-null integrity of fetched payload."""
        pass

    @abstractmethod
    def normalize(self, df: pd.DataFrame) -> pd.DataFrame:
        """Normalizes data into canonical schema format."""
        pass

    @abstractmethod
    def metadata(self) -> Dict[str, Any]:
        """Returns provider metadata description."""
        pass

class MarketDataProvider(BaseDataProvider):
    """Abstract base class for market stock price data providers."""
    pass

class FundamentalDataProvider(BaseDataProvider):
    """Abstract base class for fundamental financial statements providers."""
    pass

class ConstituentProvider(BaseDataProvider):
    """Abstract base class for point-in-time constituent membership providers."""
    pass
