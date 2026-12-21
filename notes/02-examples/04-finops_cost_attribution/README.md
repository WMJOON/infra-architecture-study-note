# 04. FinOps & Cost Attribution — 고객사·기능·Agent별 비용 귀속 및 공헌이익 분석

> **상위 목차:** [실전 의사결정 예제](../README.md) · **온톨로지 활용 비중:** 중간 (고객사-기능-원가풀-배부기준 구조 선언 + ABC 행렬 귀속)

---

## 1. 비즈니스 질문과 관심사 분리

멀티테넌트 AI Agent SaaS 플랫폼에서 **공유 인프라 비용**(Shared GPU 클러스터, Vector 인덱스 클러스터, 관측성·코어 인프라)을 고객사 수로 단순 균등 배부(Naive Equal Split)하면 치명적인 수익성 착시가 발생합니다. 월 구독료가 낮은 고객사가 자동화 배치나 대량 추론으로 공유 자원을 독점하는 **시끄러운 이웃(Noisy Neighbor)** 현상이 벌어져도, 균등 배부 리포트에서는 모든 고객사가 흑자로 보일 수 있기 때문입니다.

본 예제는 3개 고객사(EnterpriseA · GrowthB · StarterC, 월 총매출 `$42,500`, 월 총원가 `$18,400`)와 3개 AI Agent 기능(SupportAgent · DocSearch · AnalyticsCopilot)을 대상으로 **활동기준 비례 배부**(Proportional Usage-based ABC)와 **단순 균등 배부**(Naive Equal Split)를 비교합니다.

- **`topology/` (RDF/OWL + SHACL):** `Tenant → Feature → Direct CostPool` 및 `Shared CostPool → AllocationDriver` 의 순수 구조 관계와 조인 키만 선언합니다. SHACL 규칙으로 모든 `CostPool` 의 유형(`Direct` 또는 `Shared`)을 검증하고, **모든 `Shared` 원가 풀이 반드시 1개의 `AllocationDriver`를 참조**하도록 강제합니다.
- **`data/` (CSV):** 고객사별 월 구독 매출·활성 좌석 수(`tenant_revenue.csv`), 고객사×기능별 토큰·벡터 쿼리 사용량(`usage_metrics.csv`), 원가 풀별 단가·월 고정비(`cost_pools.csv`)를 정형 데이터로 관리합니다.
- **`scripts/analyze.py` (SPARQL + NumPy):** SHACL 검증 후 SPARQL로 직접/공유 원가 귀속 그래프를 추출하고, NumPy 행렬 연산으로 고객사별 공헌이익(Contribution Margin)·매출총이익(Gross Margin)·배부 왜곡액(Allocation Distortion)을 산출합니다.

---

## 2. FinOps 원가 귀속 토폴로지

```mermaid
flowchart LR
    subgraph Tenants["고객사 (Tenants)"]
        T1["EnterpriseA (Enterprise)"]
        T2["GrowthB (Growth)"]
        T3["StarterC (Starter)"]
    end

    subgraph Features["AI Agent 기능 (Features)"]
        F1["SupportAgent"]
        F2["DocSearch"]
        F3["AnalyticsCopilot"]
    end

    subgraph Direct["직접 원가 풀 (Direct CostPools)"]
        DP1["LLM API ($4.00 / 1M tokens)"]
        DP2["Vector Query ($0.80 / 1k queries)"]
    end

    subgraph Shared["공유 원가 풀 (Shared CostPools)"]
        SP1["Shared GPU Cluster ($7,200/mo)"]
        SP2["Vector Index Cluster ($3,000/mo)"]
        SP3["Platform Observability ($1,800/mo)"]
    end

    subgraph Drivers["배부 기준 (AllocationDrivers)"]
        DR1["token_share"]
        DR2["query_share"]
        DR3["seat_share"]
    end

    T1 --> F1
    T2 --> F2
    T3 --> F3
    F1 --> DP1
    F2 --> DP2
    F3 --> DP1
    SP1 --> DR1
    SP2 --> DR2
    SP3 --> DR3
```

---

## 3. 토폴로지 · 데이터 · 실행 파이프라인

| 파일 | 역할 |
|---|---|
| [`topology/tbox.ttl`](topology/tbox.ttl) | `Tenant`, `Feature`, `CostPool`, `AllocationDriver` 클래스 및 조인 키·관계 속성 정의 |
| [`topology/abox.ttl`](topology/abox.ttl) | 3개 고객사, 3개 AI Agent 기능, 2개 직접 원가 풀, 3개 공유 원가 풀, 3개 배부 기준 선언 |
| [`topology/shapes.ttl`](topology/shapes.ttl) | `CostPool` 의 `costType` 열거형 및 `Shared` 풀의 `allocatedBy` 필수 참조 SHACL 검증 |
| [`data/tenant_revenue.csv`](data/tenant_revenue.csv) | 고객사별 월 구독 매출(USD) 및 활성 좌석 수 |
| [`data/usage_metrics.csv`](data/usage_metrics.csv) | 고객사×기능별 월간 LLM 토큰(1M 단위) 및 벡터 쿼리(1k 단위) 사용량 |
| [`data/cost_pools.csv`](data/cost_pools.csv) | 직접 원가 풀 단가 및 공유 원가 풀 월간 고정비 |
| [`queries/01-extract_direct_topology.rq`](queries/01-extract_direct_topology.rq) | 고객사→기능→직접 원가 풀 매핑을 추출하는 SPARQL 질의 |
| [`queries/02-extract_shared_pools.rq`](queries/02-extract_shared_pools.rq) | 공유 원가 풀→배부 기준(`AllocationDriver`) 매핑을 추출하는 SPARQL 질의 |
| [`scripts/analyze.py`](scripts/analyze.py) | SHACL 검증 → SPARQL 추출 → NumPy ABC vs 균등 배부 계산 → `outputs/report.json` |
| [`tests/test_example.py`](tests/test_example.py) | SHACL 통과, `allocatedBy` 누락 공유 풀 차단(음성 테스트), 총원가 보존 및 숨은 적자 고객 탐지 검증 |

### ABC 고객사별 총원가 귀속 수식

고객사 $i$ 의 월간 총원가 $C_i^{\text{ABC}}$ 는 기능별 직접 변동원가와 배부 기준 $d(p)$ 에 따른 공유 원가 비례 배부액의 합으로 계산합니다.

$$
C_i^{\text{ABC}} = \underbrace{\sum_{f \in F_i} \sum_{p \in P_{\text{direct}}(f)} u_{i,f,p} \cdot r_p}_{\text{직접 원가}} + \underbrace{\sum_{p \in P_{\text{shared}}} M_p \cdot \frac{w_{i, d(p)}}{\sum_{k} w_{k, d(p)}}}_{\text{ABC 공유 원가 배부}}
$$

---

## 4. 실행 결과 (`outputs/report.json` 기준)

> 실행 명령: `python3 scripts/analyze.py` · 회귀 테스트: `pytest --import-mode=importlib tests/test_example.py` (**3 passed**) · SHACL: **PASS**

### 플랫폼 전체 요약

- **월간 총매출**: `$42,500.00` · **직접 원가 합계**: `$6,400.00` · **공유 원가 합계**: `$12,000.00` · **월간 총원가**: `$18,400.00`
- **전체 공헌이익**: `$36,100.00` (**84.94%**) · **전체 매출총이익**: `$24,100.00` (**56.71%**)
- **ABC 전환으로 드러난 숨은 적자 고객사**: **GrowthB**

### 고객사별 수익성 비교 (Proportional ABC vs Naive Equal Split)

| 고객사 (티어) | 월 매출 | 직접 원가 | 공헌이익 (률) | ABC 공유 원가 | ABC 매출총이익 (률) | 균등 공유 원가 | 균등 매출총이익 (률) | 배부 왜곡액 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **EnterpriseA** (Enterprise) | `$28,000.00` | `$1,680.00` | `$26,320.00` (94.00%) | `$3,900.00` | **`+$22,420.00` (+80.07%)** | `$4,000.00` | `+$22,320.00` (+79.71%) | `-$100.00` |
| **GrowthB** (Growth) | `$9,000.00` | `$4,160.00` | `$4,840.00` (53.78%) | `$7,000.00` | **`-$2,160.00` (-24.00%)** | `$4,000.00` | `+$840.00` (+9.33%) | **`+$3,000.00`** |
| **StarterC** (Starter) | `$5,500.00` | `$560.00` | `$4,940.00` (89.82%) | `$1,100.00` | **`+$3,840.00` (+69.82%)** | `$4,000.00` | `+$940.00` (+17.09%) | **`-$2,900.00`** |
| **합계 (보존 불변식)** | **`$42,500.00`** | **`$6,400.00`** | **`$36,100.00` (84.94%)** | **`$12,000.00`** | **`+$24,100.00` (+56.71%)** | **`$12,000.00`** | **`+$24,100.00` (+56.71%)** | **`$0.00`** |

### 공유 원가 풀별 배부 상세 (`$12,000.00/월`)

| 공유 원가 풀 | 배부 기준 | 월 고정비 | EnterpriseA (ABC) | GrowthB (ABC) | StarterC (ABC) | 균등 배부 (각사) |
|---|---|---:|---:|---:|---:|---:|
| **Shared GPU Inference Cluster** | `token_share` | `$7,200.00` | `$1,800.00` (25.00%) | `$4,800.00` (66.67%) | `$600.00` (8.33%) | `$2,400.00` |
| **Shared Vector Index Cluster** | `query_share` | `$3,000.00` | `$900.00` (30.00%) | `$1,800.00` (60.00%) | `$300.00` (10.00%) | `$1,000.00` |
| **Platform Observability & Core Infra** | `seat_share` | `$1,800.00` | `$1,200.00` (66.67%) | `$400.00` (22.22%) | `$200.00` (11.11%) | `$600.00` |

### AI Agent 기능별 직접 원가 비중 (`$6,400.00/월`)

| 기능 | 직접 원가 합계 | 비중 | EnterpriseA | GrowthB | StarterC |
|---|---:|---:|---:|---:|---:|
| **AnalyticsCopilot** | `$2,664.00` | 41.62% | `$480.00` | **`$2,080.00`** | `$104.00` |
| **SupportAgent** | `$2,316.00` | 36.19% | `$664.00` | `$1,408.00` | `$244.00` |
| **DocSearch** | `$1,420.00` | 22.19% | `$536.00` | `$672.00` | `$212.00` |

---

## 5. PM 의사결정 요약 및 온톨로지 적용 비교

### ① PM 가격 정책 · 티어링 권고안

1. **GrowthB의 시끄러운 이웃(Noisy Neighbor) 적자 해소**: 단순 균등 배부에서는 GrowthB가 월 `+$840.00` (+9.33%) 흑자로 보이지만, 실제 토큰 점유율 66.67%·쿼리 점유율 60.00%를 반영한 ABC 기준에서는 월 **`-$2,160.00` (-24.00%) 적자**입니다. 특히 `AnalyticsCopilot` 직접 원가만 월 `$2,080.00`에 달합니다. Growth 티어에 **월간 토큰·쿼리 초과 과금**(Overage Metering)을 도입하거나, 목표 마진 50% 기준 월 최소 `$22,320.00` 규모의 Enterprise 플랜 업셀링 및 배치 쿼리 Rate Limit을 적용해야 합니다.
2. **StarterC 저평가 바로잡기**: 균등 배부에서는 StarterC에 월 `$2,900.00`이 과대 배부되어 마진 17.09%의 저수익 고객으로 오인되었으나, 실제 ABC 마진은 **69.82%**(`+$3,840.00/월`)의 우량 고객입니다. 불필요한 가격 인상으로 이탈을 유발하는 대신 유지(Retention)와 좌석 확장을 유도해야 합니다.

### ② 온톨로지 적용 vs 단순 CSV/Python 비교

이 예제의 온톨로지 활용 비중은 **중간**입니다. 다수의 공유 원가 풀과 배부 기준, 고객사-기능 간 다대다 관계를 거버넌스 규칙과 함께 관리할 때 의미가 생깁니다.

| 관점 | 온톨로지 구조 + 외부 CSV/NumPy | 단순 CSV + Python 스크립트 |
|---|---|---|
| **유리한 상황** | 수십 개의 마이크로서비스·AI Agent 기능·공유 클러스터가 추가되며 **배부 기준 누락이나 미귀속 원가 풀(Unallocated Pool)을 CI 단계에서 자동 차단**해야 할 때 | 고객사 3~5개, 공유 풀 2~3개 수준의 월말 일회성 정산 리포트 |
| **장점** | SHACL이 `allocatedBy` 없는 `Shared` 원가 풀을 실행 전에 차단하고, 새로운 원가 풀 추가 시 그래프와 CSV를 분리해 감사 추적성(Auditability)을 확보 | 별도 TTL 스키마 없이 Pandas `groupby` 몇 줄로 10분 내 구현 가능 |
| **주의점** | 금액·사용량 같은 시계열 수치를 RDF에 넣으면 성능과 유지보수가 악화되므로 반드시 외부 CSV/DW에 분리해야 함 | 배부 규칙이 Python 코드 `if/elif`에 흩어지면 신규 공유 인프라 추가 시 원가 배부 누락이 조용히 발생함 |

---

## 6. 실행 방법

```bash
cd infra-architecture-study-note/notes/02-examples/04-finops_cost_attribution
python3 scripts/analyze.py
pytest --import-mode=importlib tests/test_example.py
```
