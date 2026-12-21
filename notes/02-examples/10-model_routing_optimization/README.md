# 10. Model Routing Optimization — AI Agent 모델 라우팅 선형계획법(LP) 최적화

> **상위 목차:** [실전 의사결정 예제](../README.md) · **온톨로지 활용 비중:** 낮음 (허용 라우팅 구조 선언 + SciPy LP 최적화)

---

## 1. 비즈니스 질문과 관심사 분리

**AI Agent의 3개 업무 유형(총 월 100만 건)을 3개 모델 티어(Small · Mid · Large)에 배분할 때, 전체 성공률 92% 이상·평균 지연시간 1.5초 이하·모델별 쿼터 상한을 모두 만족하면서 월간 추론 비용을 최소화하는 최적 배분 비율은 무엇인가?**

- **`topology/` (RDF/OWL + SHACL):** `TaskType`, `ModelTier`, 허용 라우팅 경로(`RoutingCapability`), `QualityConstraint` 정책 키의 순수 구조만 선언합니다. 수요·단가·쿼터·성공률·지연시간은 TTL에 넣지 않습니다.
- **`data/` (CSV · YAML):** 업무×모델별 성공률·지연시간(`routing_matrix.csv`)과 모델 단가·쿼터·업무 수요·SLA 임계치(`constraints.yaml`)를 정형 데이터로 관리합니다.
- **`scripts/analyze.py` (SPARQL + SciPy HiGHS):** SPARQL로 허용 라우팅 구조를 추출하고 외부 데이터와 조인해 선형계획법(LP) 및 잠재가격(Shadow Price)을 계산합니다.

### 모델 티어 제원 (`data/constraints.yaml`)

| 모델 티어 | 요청당 단가 (USD) | 월간 쿼터 상한 (건) |
|---|---:|---:|
| **Small** | `$0.001` | 600,000 |
| **Mid** | `$0.004` | 500,000 |
| **Large** | `$0.015` | 1,000,000 |

### 업무별 월간 수요 및 모델별 성능 (`data/routing_matrix.csv`)

| 업무 유형 | 월간 수요 (비중) | Small (성공률 / 지연) | Mid (성공률 / 지연) | Large (성공률 / 지연) |
|---|---:|---:|---:|---:|
| **Simple FAQ** | 500,000건 (50%) | 94% / 0.40 s | 97% / 0.90 s | 99% / 1.80 s |
| **Order/Tool** | 350,000건 (35%) | 78% / 0.60 s | 92% / 1.30 s | 97% / 2.40 s |
| **Complex Reasoning** | 150,000건 (15%) | 52% / 0.90 s | 80% / 1.80 s | 95% / 3.20 s |

- 전역 SLA 제약: 최소 전체 가중 성공률 **92.0% 이상**, 최대 평균 응답 지연시간 **1.50초 이하**

---

## 2. 토폴로지 · 데이터 · 선형계획법(LP) 수식

| 파일 | 역할 |
|---|---|
| [`topology/tbox.ttl`](topology/tbox.ttl) | `ModelTier`, `TaskType`, `RoutingCapability`, `QualityConstraint` 순수 구조 및 조인 키 정의 |
| [`topology/abox.ttl`](topology/abox.ttl) | 3개 업무 × 3개 모델 허용 라우팅 링크(9개) 및 정책 키 선언 |
| [`topology/shapes.ttl`](topology/shapes.ttl) | 라우팅 링크의 업무-모델 참조 무결성과 필수 조인 키 SHACL 검증 |
| [`data/routing_matrix.csv`](data/routing_matrix.csv) | 업무×모델별 측정 성공률 및 평균 지연시간 |
| [`data/constraints.yaml`](data/constraints.yaml) | 모델 단가·쿼터 상한, 업무별 월간 수요, 전역 SLA 임계치 |
| [`queries/01-extract_routing_matrix.rq`](queries/01-extract_routing_matrix.rq) | 허용 라우팅 경로 및 조인 키를 추출하는 SPARQL 질의 |
| [`scripts/analyze.py`](scripts/analyze.py) | SHACL 검증 → SPARQL 추출 → `scipy.optimize.linprog(method="highs")` → `outputs/report.json` |
| [`tests/test_example.py`](tests/test_example.py) | SHACL, LP 제약 충족, Naive 대비 절감률, 수요 균형 회귀 검증 |

업무 $i$ 의 요청 중 모델 $j$ 로 라우팅하는 월간 요청 수를 $x_{ij} \ge 0$ 라 하면, 목적함수와 제약조건은 다음과 같습니다.

$$
\min_{x \ge 0} \sum_{i} \sum_{j} c_{j} x_{ij}
$$

$$
\sum_{j} x_{ij} = D_{i} \quad (\forall i), \qquad \sum_{i, j} s_{ij} x_{ij} \ge 0.92 \times 1{,}000{,}000
$$

$$
\sum_{i, j} l_{ij} x_{ij} \le 1.50 \times 1{,}000{,}000, \qquad \sum_{i} x_{ij} \le Q_{j} \quad (\forall j)
$$

---

## 3. 실행 결과 (`outputs/report.json` 기준)

> 실행 명령: `python3 scripts/analyze.py` · 회귀 테스트: `pytest --import-mode=importlib tests/test_example.py` (**2 passed**) · SHACL: **PASS**

```mermaid
flowchart LR
    T1["Simple FAQ (500,000건 / 50%)"] -->|"100.0% (500,000건)"| M1["Small ($0.001/req)"]
    T2["Order/Tool (350,000건 / 35%)"] -->|"100.0% (350,000건)"| M2["Mid ($0.004/req)"]
    T3["Complex Reasoning (150,000건 / 15%)"] -->|"64.44% (96,667건)"| M2
    T3 -->|"35.56% (53,333건)"| M3["Large ($0.015/req)"]
```

### 기준선 대비 전략 비교

| 라우팅 전략 | 월간 비용 (USD) | 달성 성공률 | 평균 지연 (초) | 성공률 제약 ($\ge 92\%$) | 지연 제약 ($\le 1.5$ 초) | 쿼터 제약 | 종합 판정 |
|---|---:|---:|---:|:---:|:---:|:---:|:---:|
| **Naive All-Small** | `$1,000.00` | 82.10% | 0.5450 s | FAIL | PASS | FAIL | 불가 |
| **Naive All-Large** | `$15,000.00` | 97.70% | 2.2200 s | PASS | FAIL | PASS | 불가 |
| **Optimal LP Routing** | **`$3,086.67`** | **92.00%** | **0.9997 s** | **PASS** | **PASS** | **PASS** | **최적해** |

- **Naive All-Large 대비 절감액**: 월 **`$11,913.33`** (연 **`$142,959.96`**), **79.42% 절감**
- **평균 지연시간 단축**: 2.2200초 → **0.9997초** (55.0% 단축)

### 최적 LP 배분 행렬

| 업무 유형 | 월간 수요 | Small 배분 (비율) | Mid 배분 (비율) | Large 배분 (비율) |
|---|---:|---:|---:|---:|
| **Simple FAQ** | 500,000건 | 500,000.00건 (100.00%) | 0.00건 (0.00%) | 0.00건 (0.00%) |
| **Order/Tool** | 350,000건 | 0.00건 (0.00%) | 350,000.00건 (100.00%) | 0.00건 (0.00%) |
| **Complex Reasoning** | 150,000건 | 0.00건 (0.00%) | 96,666.67건 (64.44%) | 53,333.33건 (35.56%) |
| **모델별 합계 (쿼터 사용률)** | **1,000,000건** | **500,000.00건 (83.33%)** | **446,666.67건 (89.33%)** | **53,333.33건 (5.33%)** |

---

## 4. 잠재가격(Shadow Price) 해석과 온톨로지 적용 트레이드오프

### ① Shadow Price와 PM 인사이트

| 제약조건 | 상태 (Binding 여부) | Shadow Price 해석 |
|---|---|---|
| **전체 성공률 $\ge 92\%$** | **Binding (경계 도달)** | 성공률 목표를 **+1%p** 상향(92% → 93%)할 때마다 월 추론 비용이 **`+$733.33`** 증가합니다 (성공 1건당 한계비용 `$0.073333`). |
| **평균 지연시간 $\le 1.50$ 초** | Non-Binding (여유 0.5003초) | Shadow Price = **`$0.00`**. 지연 상한을 완화해도 추가 비용 절감은 없습니다. |
| **모델 쿼터 상한 (Small/Mid/Large)** | Non-Binding (최대 89.33% 사용) | Shadow Price = **`$0.00`**. 현재 트래픽에서는 쿼터 증설이 불필요합니다. |

### ② 온톨로지 적용 vs 단순 CSV/Python 비교

| 관점 | 온톨로지 구조 + 외부 CSV/YAML + LP | 단순 CSV + Python 스크립트 |
|---|---|---|
| **유리한 상황** | 보안·규정 준수 때문에 **특정 업무는 특정 모델로만 라우팅 가능(예: PII 업무는 사내 모델 한정)** 한 허용 경로 제약이 복잡할 때 | 모든 업무×모델 조합이 허용되는 단순 비용 최소화 LP |
| **장점** | 허용된 `RoutingCapability` 링크만 그래프에 선언하고 SHACL로 무결성을 검증하며, 벤치마크 성능·가격 갱신은 `data/*.csv`만 교체 | LP 모델링 자체는 행렬 연산이므로 CSV + SciPy만으로 가장 빠르게 프로토타이핑 가능 |
| **주의점** | 이 문제의 핵심 가치는 **LP 최적화와 Shadow Price 산출**에 있으므로 온톨로지는 허용 경로/정책 메타데이터로만 얇게 두어야 함 | 라우팅 금지 규칙을 코드에 `if`문으로 흩어 놓으면 정책 변경 시 누락 위험이 커짐 |
