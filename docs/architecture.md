# System Architecture & Technical Specification

## 1. Overview
The Empirical Research Platform is engineered as a multi-tier quantitative research engine designed specifically to eliminate common empirical finance biases—most notably **look-ahead bias** and **survivorship bias**.

The architecture decouples data ingestion, point-in-time state management, feature engineering, panel econometrics, factor sorting, and interactive presentation.

## 2. Layered Architecture Design

```
+-------------------------------------------------------------------+
|                        PRESENTATION LAYER                         |
|    FastAPI REST Backend  <--->  React + TypeScript Dashboard      |
+-------------------------------------------------------------------+
                                  ^
                                  | (Experiment Queries / Reports)
+-------------------------------------------------------------------+
|                         ANALYTICAL ENGINE                         |
|   Panel Econometrics (OLS, FE, RE) | Quantile Portfolio Sorting    |
|   Multiple Testing Correction (FDR)| Robustness Sensitivity Suite  |
+-------------------------------------------------------------------+
                                  ^
                                  | (Canonical Panel Parquet/DuckDB)
+-------------------------------------------------------------------+
|                   TEMPORAL & FEATURE CALCULATOR                   |
|   Point-in-Time Alignment Engine  | Effective Date Filters        |
|   Forward Return Calculator (3M, 6M, 12M) | Ratio Standardizer    |
+-------------------------------------------------------------------+
                                  ^
                                  | (Validated Point-in-Time Data)
+-------------------------------------------------------------------+
|                        CANONICAL DATA CORE                        |
|   DuckDB OLAP Engine | Provenance Logger | Data Quality Audit     |
+-------------------------------------------------------------------+
                                  ^
                                  | (Raw Source Ingestion)
+-------------------------------------------------------------------+
|                         INGESTION ADAPTERS                        |
|   NSE Archival Provider | Yahoo Finance API | Manual CSV Adapter  |
+-------------------------------------------------------------------+
```

## 3. Storage Engine: DuckDB
DuckDB serves as the primary in-process analytical storage engine (`data/processed/research_bank.duckdb`). It enables high-throughput vector processing for longitudinal cross-sectional data and direct export/import integration with PyArrow and Parquet files.
