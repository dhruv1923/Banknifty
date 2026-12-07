import json
from pathlib import Path
from typing import Dict, Any, List
import pandas as pd
from app.core.logging import logger

class DataQualityEngine:
    """Performs automated empirical data quality audits and renders HTML/JSON reports."""

    def audit_dataset(
        self,
        panel_df: pd.DataFrame,
        output_dir: str = "reports"
    ) -> Dict[str, Any]:
        """Runs quality checks for duplicate observations, impossible ratios, negative values, and gaps."""
        out_path = Path(output_dir)
        out_path.mkdir(parents=True, exist_ok=True)

        total_rows = len(panel_df)
        if total_rows == 0:
            return {"status": "EMPTY", "total_observations": 0}

        # Check duplicates
        dup_count = int(panel_df.duplicated(subset=['symbol', 'as_of_date']).sum())

        # Missing values per variable
        missing_counts = panel_df.isnull().sum().to_dict()

        # Impossible values check (e.g. Negative CRAR or PCR > 200%)
        anomalies = []
        if 'crar' in panel_df.columns:
            neg_crar = int((panel_df['crar'] < 0).sum())
            if neg_crar > 0:
                anomalies.append(f"Found {neg_crar} negative CRAR observations.")

        if 'gnpa_ratio' in panel_df.columns:
            invalid_npa = int((panel_df['gnpa_ratio'] > 100).sum())
            if invalid_npa > 0:
                anomalies.append(f"Found {invalid_npa} GNPA observations exceeding 100%.")

        score = max(0.0, round(100.0 - (dup_count * 5) - (len(anomalies) * 10), 2))

        report_dict = {
            "status": "PASS" if score >= 80.0 else "WARNING",
            "quality_score": score,
            "total_observations": total_rows,
            "duplicate_observations": dup_count,
            "anomalies_detected": anomalies,
            "missing_values_by_column": missing_counts
        }

        # Save JSON Report
        json_file = out_path / "data_quality_report.json"
        with open(json_file, "w", encoding="utf-8") as f:
            json.dump(report_dict, f, indent=2)

        # Save HTML Report
        html_file = out_path / "data_quality_report.html"
        html_content = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <title>Data Quality Audit Report</title>
            <style>
                body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; padding: 2rem; background: #0f172a; color: #f8fafc; }}
                .card {{ background: #1e293b; border-radius: 8px; padding: 1.5rem; margin-bottom: 1.5rem; border: 1px solid #334155; }}
                h1 {{ color: #38bdf8; margin-top: 0; }}
                .score {{ font-size: 2.5rem; font-weight: bold; color: {'#4ade80' if score >= 80 else '#f87171'}; }}
                table {{ width: 100%; border-collapse: collapse; margin-top: 1rem; }}
                th, td {{ padding: 0.75rem; text-align: left; border-bottom: 1px solid #334155; }}
                th {{ background: #0f172a; color: #94a3b8; }}
            </style>
        </head>
        <body>
            <div class="card">
                <h1>Data Quality Audit Summary</h1>
                <p>Status: <strong>{report_dict['status']}</strong></p>
                <div class="score">Quality Score: {score} / 100</div>
            </div>
            <div class="card">
                <h2>Inspection Metrics</h2>
                <ul>
                    <li>Total Panel Observations: {total_rows}</li>
                    <li>Duplicate Records: {dup_count}</li>
                    <li>Anomalies Flagged: {len(anomalies)}</li>
                </ul>
            </div>
        </body>
        </html>
        """
        with open(html_file, "w", encoding="utf-8") as f:
            f.write(html_content)

        logger.info(f"Data Quality Audit Completed: Score={score}/100. Generated {html_file}")
        return report_dict
