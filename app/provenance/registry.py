import hashlib
import json
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Dict, Any
from pydantic import BaseModel
from app.core.logging import logger

class ProvenanceMetadata(BaseModel):
    provenance_id: str
    dataset_name: str
    retrieved_at: str
    source: str
    source_reference: str
    authenticity_status: str = "UNKNOWN"
    git_commit: str
    content_hash: str
    row_count: int

class ProvenanceRegistry:
    """Tracks and registers cryptographic dataset provenance and pipeline metadata."""
    
    def __init__(self, metadata_dir: str = "data/metadata", registry_filename: str = "provenance_registry.json"):
        self.metadata_dir = Path(metadata_dir)
        self.metadata_dir.mkdir(parents=True, exist_ok=True)
        self.registry_file = self.metadata_dir / registry_filename

    def _get_git_commit(self) -> str:
        try:
            res = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                capture_output=True,
                text=True,
                check=True
            )
            return res.stdout.strip()
        except Exception:
            return "UNKNOWN_COMMIT"

    def compute_hash(self, content: bytes) -> str:
        return hashlib.sha256(content).hexdigest()

    def register_dataset(
        self,
        dataset_name: str,
        content: bytes,
        source: str,
        source_reference: str,
        row_count: int,
        authenticity_status: str = "UNKNOWN",
    ) -> ProvenanceMetadata:
        content_hash = self.compute_hash(content)
        provenance_id = f"PROV_{dataset_name.upper()}_{content_hash[:8]}"
        
        meta = ProvenanceMetadata(
            provenance_id=provenance_id,
            dataset_name=dataset_name,
            retrieved_at=datetime.utcnow().isoformat(),
            source=source,
            source_reference=source_reference,
            authenticity_status=authenticity_status,
            git_commit=self._get_git_commit(),
            content_hash=content_hash,
            row_count=row_count
        )
        
        registry_data = {}
        if self.registry_file.exists():
            try:
                with open(self.registry_file, "r", encoding="utf-8") as f:
                    registry_data = json.load(f)
            except Exception:
                registry_data = {}

        registry_data[provenance_id] = meta.model_dump()

        with open(self.registry_file, "w", encoding="utf-8") as f:
            json.dump(registry_data, f, indent=2)

        logger.info(f"Registered provenance {provenance_id} for dataset '{dataset_name}' ({row_count} rows)")
        return meta
