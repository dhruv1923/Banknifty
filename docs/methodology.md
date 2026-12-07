# Econometric & Empirical Methodology

## 1. Research Question & Core Hypotheses
This study evaluates whether publicly available fundamental financial ratios contain statistically significant explanatory power for subsequent stock returns of NIFTY Bank constituents between 2016 and 2026.

- **Primary Null Hypothesis ($H_0$)**:
  $$\beta_k = 0 \quad \forall k$$
  Fundamental ratios have no statistically significant relationship with subsequent excess stock returns.
- **Alternative Hypothesis ($H_1$)**:
  $$\exists k \text{ s.t. } \beta_k \neq 0$$
  At least one fundamental ratio contains statistically significant explanatory power for subsequent returns.

## 2. Panel Econometric Models

### 2.1 Pooled OLS
$$R_{it+h} = \beta_0 + \sum_{k} \beta_k X_{it}^{(k)} + \varepsilon_{it}$$

### 2.2 Bank Fixed Effects
$$R_{it+h} = \alpha_i + \sum_{k} \beta_k X_{it}^{(k)} + \varepsilon_{it}$$

### 2.3 Time Fixed Effects
$$R_{it+h} = \gamma_t + \sum_{k} \beta_k X_{it}^{(k)} + \varepsilon_{it}$$

### 2.4 Two-Way Bank + Time Fixed Effects (Baseline Model)
$$R_{it+h} = \alpha_i + \gamma_t + \sum_{k} \beta_k X_{it}^{(k)} + \varepsilon_{it}$$

Where:
- $R_{it+h}$ is the excess return of bank $i$ over horizon $h \in \{3\text{M}, 6\text{M}, 12\text{M}\}$ starting at date $t$.
- $X_{it}^{(k)}$ is fundamental ratio $k$ available at time $t$ ($\text{effective\_date} \le t$).
- $\alpha_i$ represents bank-specific unobserved heterogeneity.
- $\gamma_t$ represents period-specific macroeconomic shocks.

## 3. Robust Inference
- Standard errors are clustered at the Bank level ($\alpha_i$) to handle within-entity autocorrelation.
- Heteroskedasticity-Consistent (HC3) standard errors are computed to handle variance non-constancy.
- False Discovery Rate (FDR) corrections using the Benjamini-Hochberg procedure are applied across ratio specifications to prevent p-hacking.
