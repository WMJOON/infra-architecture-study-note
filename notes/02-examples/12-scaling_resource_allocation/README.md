# 12. Scaling & Resource Allocation — 시간대별 수요 변동에 따른 혼합 정수 계획법(MILP) 서버 운영 최적화

> **상위 목차:** [실전 의사결정 예제](../README.md) · **온톨로지 활용 비중:** 낮음 (가용성·SLA 풀 제약 선언 + SciPy HiGHS MILP 최적화)

---

## 1. 비즈니스 질문과 관심사 분리

AI Agent 서비스의 트래픽은 주간 업무 시간대(피크 1,060 RPS)와 심야 시간대(저점 360 RPS) 간에 **2.94배**의 뚜렷한 일중 변동(Diurnal Pattern)을 보입니다. 이때 **1년 약정 Reserved 인스턴스 몇 대를 상시 베이스라인으로 계약하고, 시간대별로 On-Demand와 Spot 인스턴스를 어떻게 조합해야 실시간 SLA를 지키면서 월간 인프라 비용을 최소화할 수 있는가?**

본 예제는 실시간 응답이 필수인 `RealtimeAgent`(주간 피크 960 RPS)와 비동기 처리용 `AsyncBatch`(심야 피크 300 RPS)의 24시간 수요 프로파일을 대상으로 3가지 운영 전략을 비교합니다.

1. **Static Peak Provisioning**: 피크 시간대(18대)에 맞춘 On-Demand 고정 상시 배치
2. **100% On-Demand Reactive Auto-Scaling**: 약정 없이 매시간 수요에 맞춰 On-Demand 탄력 확장(스케일업 콜드스타트 페널티 포함)
3. **Hybrid Optimal (MILP)**: 최적 상시 Reserved 베이스라인 + 시간대별 On-Demand + 비동기 배치용 Spot 혼합 최적화

- **`topology/` (RDF/OWL + SHACL):** `ComputePool`, `ScalingPolicy`, `ServiceTier` 와 `slaCritical`·`isPreemptible` 가용성 속성만 선언합니다. SHACL 규칙으로 **`slaCritical = true` 인 `RealtimeAgent`가 선점형 `SpotFallback`에만 단독 의존할 수 없고 반드시 1개 이상의 비선점형 풀(`Reserved` 또는 `On-Demand`)을 허용**하도록 강제합니다.
- **`data/` (CSV):** 24시간 티어별 RPS 수요(`hourly_demand.csv`), 인스턴스 풀별 시간당 단가·유효 처리량·최대 대수·콜드스타트 페널티(`instance_pricing.csv`)를 관리합니다.
- **`scripts/analyze.py` (SPARQL + SciPy HiGHS MILP):** SHACL 검증과 SPARQL 허용 풀 추출 후, `scipy.optimize.milp` 로 정수 인스턴스 대수(169개 정수 변수)를 최적화해 24시간 운영 스케줄과 월간 비용을 산출합니다.

---

## 2. 컴퓨팅 풀 가용성 토폴로지 및 24시간 배분 구조

```mermaid
flowchart LR
    subgraph Tiers["AI Agent 서비스 티어"]
        T1["RealtimeAgent (slaCritical=true)"]
        T2["AsyncBatch (slaCritical=false)"]
    end

    subgraph Pools["허용 컴퓨팅 풀 (SHACL 검증)"]
        P1["Reserved 1yr ($1.65/h · 60 RPS)"]
        P2["On-Demand ($3.00/h · 60 RPS)"]
        P3["Spot Fallback ($0.90/h · 유효 51 RPS)"]
    end

    subgraph Policies["스케일링 정책 & MILP"]
        POL1["ScheduledBaseline (상시 8대)"]
        POL2["ReactiveAutoScale (시간대별 탄력 확장)"]
    end

    T1 --> P1
    T1 --> P2
    T2 --> P1
    T2 --> P2
    T2 --> P3
    P1 --> POL1
    P2 --> POL2
    P3 --> POL2
```

---

## 3. 토폴로지 · 데이터 · 실행 파이프라인

| 파일 | 역할 |
|---|---|
| [`topology/tbox.ttl`](topology/tbox.ttl) | `ComputePool`, `ScalingPolicy`, `ServiceTier` 클래스 및 `isPreemptible`·`slaCritical` 속성 정의 |
| [`topology/abox.ttl`](topology/abox.ttl) | 3개 컴퓨팅 풀(Reserved · On-Demand · Spot), 2개 스케일링 정책, 2개 서비스 티어 허용 관계 선언 |
| [`topology/shapes.ttl`](topology/shapes.ttl) | `slaCritical = true` 티어가 `SpotFallback` 단독으로 구성되는 것을 차단하는 SHACL 규칙 |
| [`data/hourly_demand.csv`](data/hourly_demand.csv) | 00시~23시 `RealtimeAgent` 및 `AsyncBatch` 시간대별 RPS 수요 프로파일 |
| [`data/instance_pricing.csv`](data/instance_pricing.csv) | 풀별 시간당 단가, 명목·유효 용량(Spot 85% 여유 반영), 상한 대수, 콜드스타트 페널티 |
| [`queries/01-extract_scaling_topology.rq`](queries/01-extract_scaling_topology.rq) | 서비스 티어별 허용 컴퓨팅 풀과 가용성 속성을 추출하는 SPARQL 질의 |
| [`scripts/analyze.py`](scripts/analyze.py) | SHACL 검증 → SPARQL 추출 → `scipy.optimize.milp` 24시간 최적화 → `outputs/report.json` |
| [`tests/test_example.py`](tests/test_example.py) | SHACL 통과, `Spot` 단독 실시간 티어 차단(음성 테스트), 비용 우위·가동률 개선·24시간 수요 충족 검증 |

### 혼합 정수 계획법(MILP) 수식

상시 Reserved 약정 대수를 $R \in \mathbb{Z}_{\ge 0}$, 시간 $t \in \{0, \dots, 23\}$ 의 티어 $k \in \{\text{rt}, \text{batch}\}$ 별 Reserved 사용 대수 $r_{t,k}$, On-Demand 대수 $o_{t,k}$, Spot 대수 $s_{t,k}$, On-Demand 증설 대수 $u_t$ 라 하면 일간 비용 최소화 문제는 다음과 같습니다.

$$
\min \quad 24 c_R R + \sum_{t=0}^{23} \Big( c_O (o_{t,\text{rt}} + o_{t,\text{batch}}) + c_S (s_{t,\text{rt}} + s_{t,\text{batch}}) + c_{\text{cold}} u_t \Big)
$$

$$
r_{t,\text{rt}} + r_{t,\text{batch}} \le R, \qquad 60(r_{t,k} + o_{t,k}) + 51 s_{t,k} \ge D_{t,k} \quad (\forall t, k), \qquad s_{t,\text{rt}} = 0
$$

---

## 4. 실행 결과 (`outputs/report.json` 기준)

> 실행 명령: `python3 scripts/analyze.py` · 회귀 테스트: `pytest --import-mode=importlib tests/test_example.py` (**3 passed**) · SHACL: **PASS**

### 3대 서버 운영 전략 비교 (30일 기준)

| 운영 전략 | 인스턴스 구성 (저점 ~ 피크) | 일간 비용 | 월간 비용 (30일) | 평균 가동률 | Static 대비 절감 |
|---|---|---:|---:|---:|---:|
| **Static Peak Provisioning** (On-Demand 고정) | 고정 18대 | `$1,296.00` | `$38,880.00` | 59.99% | 기준선 |
| **100% On-Demand Reactive Auto-Scaling** | 6대 ~ 18대 | `$825.75` | `$24,772.50` | 94.93% | `-36.28%` |
| **Hybrid Optimal (MILP)** | **Reserved 8대 + OD 0~8대 + Spot 0~4대** | **`$531.00`** | **`$15,930.00`** | **92.54%** | **`-59.03%` (`$22,950.00/월`)** |

- **Static Peak 대비 절감액**: 월 **`$22,950.00`** (연 **`$275,400.00`**, **59.03% 절감**) · 평균 가동률 **+32.55%p** 개선 (`59.99% → 92.54%`)
- **100% On-Demand Auto-Scaling 대비 추가 절감액**: 월 **`$8,842.50`** (연 **`$106,110.00`**, **35.69% 추가 절감**)
- **Hybrid Optimal 월간 비용 구성**: Reserved `$9,504.00` (59.66%) + On-Demand `$5,400.00` (33.90%) + Spot `$891.00` (5.59%) + 콜드스타트 페널티 `$135.00` (0.85%)

### 주요 시간대별 최적 인스턴스 배분 스케줄 (`hourly_schedule` 발췌)

| 시각 | Realtime RPS | AsyncBatch RPS | Reserved (RT / Batch) | On-Demand (RT / Batch) | Spot (RT / Batch) | 총 대수 | 시간당 가동률 |
|---|---:|---:|---:|---:|---:|---:|---:|
| **03:00 (심야 저점)** | 100 | 300 | 8대 (2 / 5) | 0 / 0 | 0 / 0 | 8대 | 83.33% |
| **06:00 (전체 최소)** | 180 | 180 | 8대 (3 / 3) | 0 / 0 | 0 / 0 | 8대 | 75.00% |
| **08:00 (오전 상승)** | 460 | 120 | 8대 (8 / 0) | 0 / 0 | 0 / 3 | 11대 | 91.63% |
| **11:00 (오전 피크)** | 880 | 100 | 8대 (8 / 0) | 7 / 0 | 0 / 2 | 17대 | 97.80% |
| **14:00 (일간 피크)** | 960 | 100 | 8대 (8 / 0) | 8 / 0 | 0 / 2 | 18대 | 99.81% |
| **18:00 (퇴근 하강)** | 620 | 140 | 8대 (8 / 0) | 3 / 0 | 0 / 3 | 14대 | 93.48% |
| **21:00 (야간 전환)** | 300 | 200 | 8대 (5 / 3) | 0 / 0 | 0 / 1 | 9대 | 94.16% |

---

## 5. PM 의사결정 요약 및 온톨로지 적용 비교

### ① PM · FinOps 용량 계획 인사이트

1. **Reserved 베이스라인은 심야 저점이 아니라 '상시 24시간 교차 활용 지점(8대)'**: 심야에는 `RealtimeAgent`가 2~3대만 쓰지만 남는 Reserved 5대를 `AsyncBatch`가 그대로 흡수합니다. 주간에는 Reserved 8대 전량을 `RealtimeAgent`에 투입하고 `AsyncBatch`를 Spot(2~3대)으로 밀어내는 **주야간 풀 교차 활용** 덕분에 월 `$8,842.50`을 추가 절감합니다.
2. **실시간 SLA 무결성 보장**: `RealtimeAgent`는 전 시간대에서 Spot 배정량 **0대**를 유지하며, 피크 시간대(14:00)에도 Reserved 8대 + On-Demand 8대로 960 RPS를 100% 비선점형 자원으로 처리합니다.

### ② 온톨로지 적용 vs 단순 CSV/Python 비교

이 예제의 온톨로지 활용 비중은 **낮음**입니다. 핵심 가치는 24시간 정수 최적화(MILP)를 통한 Reserved 약정 대수 결정에 있습니다.

| 관점 | 온톨로지(가용성 제약 가드) + CSV/MILP | 단순 CSV + Python 스크립트 |
|---|---|---|
| **유리한 상황** | 다수의 서비스 티어와 클라우드 리전/풀 조합에서 **실시간 SLA 티어에 Spot 단독 배치를 금지하는 아키텍처 정책을 선언적으로 검증**할 때 | 단일 클러스터의 24시간 트래픽 로그로 Reserved 약정 대수만 빠르게 계산할 때 |
| **장점** | `shapes.ttl`이 가용성 위반 구성을 차단하고, SPARQL로 추출한 허용 풀 매트릭스가 MILP 변수 상한(`ub=0`)에 자동 반영됨 | RDF 없이 CSV + `scipy.optimize.milp` 만으로 가장 간결하게 프로토타이핑 가능 |
| **주의점** | 시간대별 RPS나 인스턴스 시간당 단가 같은 수치 데이터는 온톨로지에 넣지 않고 `data/*.csv`로 분리해야 함 | 티어별 풀 허용 규칙을 최적화 스크립트에 하드코딩하면 신규 서비스 추가 시 Spot 오배치 위험이 발생함 |

---

## 6. 실행 방법

```bash
cd infra-architecture-study-note/notes/02-examples/12-scaling_resource_allocation
python3 scripts/analyze.py
pytest --import-mode=importlib tests/test_example.py
```
