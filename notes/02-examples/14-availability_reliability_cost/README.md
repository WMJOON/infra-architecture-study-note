# 14. 가용성 목표와 인프라 이중화 비용 결정 (`14-availability_reliability_cost`)

> **상위 목차:** [실전 의사결정 예제](../README.md) · **온톨로지 활용 비중:** 중간 (직렬/병렬 이중화 토폴로지 · SHACL 형상 검증 · 해석적 가용성 + Monte Carlo 비용 시뮬레이션)

---

## 1. 비즈니스 질문과 관심사 분리

AI Agent 플랫폼이 목표 SLA **`99.95%`** (연간 허용 다운타임 `262.8분`)를 달성하려 할 때, **단일 AZ(`SingleAZ_Baseline`), 멀티 AZ(`MultiAZ_ActiveActive`), 멀티 리전(`MultiRegion_ActivePassive`) 중 어떤 이중화 아키텍처가 인프라 비용·장애 매출 손실·SLA 위약금을 합산한 총 신뢰성 비용(Total Cost of Reliability)을 최소화하는가?**

이 예제는 **이중화 구조 형상(Topology)** 과 **신뢰성·비용 수치(Data)** 를 엄격히 분리한다.

- **`topology/` (RDF/OWL + SHACL):** 3개 후보 아키텍처와 5개 핵심 컴포넌트(`ALB`, `AgentApp`, `VectorDB`, `PrimaryDB`, `ExternalLLM`)의 `SeriesGroup` vs `ParallelGroup`(`ActiveActive`, `ActivePassive`, `Failover`) 구조만 선언한다. SHACL(`ParallelGroupModeShape`)은 모든 병렬 그룹이 유효한 이중화 모드를 명시하도록 강제한다.
- **`data/components.csv` 및 `data/sla_economics.yaml`:** 컴포넌트별 단일 노드 `MTBF`/`MTTR`, 노드당 월간 비용, 레플리카 수, 페일오버 전환 시간(분), 시간당 장애 매출 손실(`` `$12,000/hr` ``), SLA 위약금 구간(`< 99.95%` 시 `` `$40,000` ``, `< 99.90%` 시 `` `$120,000` ``)을 외부 데이터로 관리한다.
- **`scripts/analyze.py` (SPARQL + 해석적 공식 + Monte Carlo):** SPARQL로 아키텍처 구조를 추출한 뒤, 직렬/병렬 합성 가용성과 `5,000년` Monte Carlo 시뮬레이션(`seed = 42`)을 실행해 연간 총 신뢰성 비용의 U자형 최적점을 도출한다.

### 합성 가용성 및 총 신뢰성 비용 모델

단일 노드 가용성 $A_{\text{node}} = \frac{\text{MTBF}}{\text{MTBF} + \text{MTTR}}$ 에 대해, $n$개 레플리카와 페일오버 전환 시간 $t_{\text{fo}}$ 를 갖는 병렬 그룹의 가용성 $A_g$ 와 전체 시스템 가용성 $A_{\text{sys}}$ 는 다음과 같다.

$$
A_g = 1 - \min\left(1, (1 - A_{\text{node}})^n + \frac{t_{\text{fo}}}{\text{MTBF} + \text{MTTR}}\right), \qquad A_{\text{sys}} = \prod_{g} A_g
$$

$$
\text{Total Cost of Reliability} = \text{Annual Infra Cost} + \text{Expected Downtime Loss} + \text{Expected SLA Penalty}
$$

---

## 2. 후보 아키텍처 이중화 구조 비교

```mermaid
flowchart LR
    subgraph SAZ["1. SingleAZ_Baseline (All Series / 1x)"]
        S1["ALB (1x)"] --> S2["AgentApp (1x)"]
        S2 --> S3["VectorDB (1x)"]
        S2 --> S4["PrimaryDB (1x)"]
        S2 --> S5["ExternalLLM (1x)"]
    end

    subgraph MAZ["2. MultiAZ_ActiveActive (Optimal / 2x)"]
        M1["ALB (2x ActiveActive)"] --> M2["AgentApp (2x ActiveActive)"]
        M2 --> M3["VectorDB (2x ActiveActive)"]
        M2 --> M4["PrimaryDB (2x Failover 6m)"]
        M2 --> M5["ExternalLLM (2x Failover 3m)"]
    end

    subgraph MR["3. MultiRegion_ActivePassive (Stretch 99.99% / 3x-4x)"]
        R1["ALB (4x ActiveActive)"] --> R2["AgentApp (4x ActiveActive)"]
        R2 --> R3["VectorDB (4x ActiveActive)"]
        R2 --> R4["PrimaryDB (4x ActivePassive 1m)"]
        R2 --> R5["ExternalLLM (3x ActiveActive 0.5m)"]
    end

    style MAZ fill:#e8f8f0,stroke:#1b8a5a,stroke-width:2px
```

---

## 3. 가용성 · Monte Carlo · 총 신뢰성 비용 분석 결과 (`outputs/report.json`)

> 실행 명령: `python3 scripts/analyze.py` · 회귀 테스트: `pytest --import-mode=importlib tests/test_example.py` (**4 passed**) · SHACL: **PASS** · 시뮬레이션: `5,000년` (`seed = 42`)

| 후보 아키텍처 | 해석적 가용성 | 기대 다운타임 (분/년) | MC P95 다운타임 (분/년) | `99.95%` SLA 위반 확률 | 연간 인프라 비용 | 기대 장애 손실 | 기대 SLA 위약금 | **연간 총 신뢰성 비용** |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **`SingleAZ_Baseline`** | `99.55262%` | `2,351.41분` | `3,108.44분` | `100.00%` | `$109,800` | `$470,281` | `$120,000` | **`$700,081`** |
| **`MultiAZ_ActiveActive`** (최적) | `99.97596%` | `126.38분` | `169.85분` | `0.04%` | `$219,600` | `$25,276` | `$16` | **`$244,892`** |
| **`MultiRegion_ActivePassive`** | `99.99607%` | `20.66분` | `27.00분` | `0.00%` | `$475,200` | `$4,132` | `$0` | **`$479,332`** |

```mermaid
xychart-beta
    title "후보 아키텍처별 연간 총 신뢰성 비용 (USD/yr — U자형 트레이드오프)"
    x-axis ["SingleAZ_Baseline", "MultiAZ_ActiveActive", "MultiRegion_ActivePassive"]
    y-axis "연간 총 비용 (USD)" 0 --> 750000
    bar [700081, 244892, 479332]
```

### PM · 아키텍처 핵심 인사이트

1. **U자형 최적점은 `MultiAZ_ActiveActive` (연간 `` `$244,892` ``):** 단일 AZ 대비 인프라 비용은 연간 `` `$109,800` `` 증가하지만, 장애 매출 손실과 SLA 위약금을 연간 `` `$564,989` `` 절감해 총 신뢰성 비용을 **65.0% 절감**한다.
2. **목표 SLA(`99.95%`) 달성 안정성:** `MultiAZ_ActiveActive`는 기대 다운타임 `126.38분/년`, P95 다운타임 `169.85분/년`으로 `99.95%` 기준(`262.8분/년`)을 여유 있게 충족하며 위반 확률도 `0.04%`에 불과하다.
3. **멀티 리전의 수확 체감 (Diminishing Marginal Returns):** `MultiRegion_ActivePassive`는 가용성을 `99.99607%` (`20.66분/년`)까지 끌어올려 `99.99%` 기준(`52.56분/년`)을 만족하지만, 장애 손실 `` `$21,144/yr` ``를 더 줄이기 위해 연간 인프라 비용 `` `$255,600` ``를 추가 투입해야 한다. 계약상 `99.99%`가 의무가 아니라면 과잉 투자다.

---

## 4. 온톨로지 적용 vs 단순 CSV/Python 비교

이 예제의 온톨로지 활용 비중은 **중간**이다. 가용성 계산과 Monte Carlo 시뮬레이션 자체는 수치 연산(`numpy`)이 핵심이지만, **직렬/병렬 이중화 구조(`SeriesGroup` vs `ParallelGroup`)와 의존성 형상**을 RDF/SHACL로 분리해 두면 형상 오류를 사전에 차단하고 다른 분석(예: 13편 Blast Radius)과 구조를 공유할 수 있다.

| 관점 | 온톨로지 (RDF/SHACL) + 외부 수치 데이터 + Python | 단순 CSV + Python 스크립트 |
|---|---|---|
| **유리한 상황** | 아키텍처 후보별 이중화 구조(`ActiveActive`, `Failover`, `ActivePassive`)를 표준 어휘로 검증하고, 단가·MTBF·위약금 시나리오를 수시로 교체해 민감도 분석을 반복할 때 | 1회성 엑셀/CSV 비용 비교표로 단일 시나리오만 빠르게 산출할 때 |
| **장점** | SHACL이 `ParallelGroup`의 `redundancyMode` 누락·오타를 계산 전에 차단하고, 토폴로지 변경 없이 `data/sla_economics.yaml`만 수정해 시간당 매출 손실 변화에 따른 최적점 이동을 즉시 재계산 가능 | RDF/SPARQL 계층 없이 CSV 한 장과 짧은 파이썬 스크립트만으로 구현 가능 |
| **주의점** | 단순 3개 아키텍처 비교만 목적이라면 온톨로지 정의 비용이 과할 수 있으므로, 전사 아키텍처 카탈로그·의존성 그래프와 연계할 때 효용이 극대화됨 | 직렬/병렬 구조와 단가/MTBF가 하나의 CSV에 뒤섞여 구조적 오류(예: 레플리카 1개에 ActiveActive 표기)를 검증하기 어려움 |

---

## 5. 실행 및 테스트 방법

```bash
python3 scripts/analyze.py
pytest --import-mode=importlib tests/test_example.py -v
```
