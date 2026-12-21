# 07. Cache Strategy Optimization — Prompt · Semantic Cache 최적 TTL 및 유사도 임계값 탐색

> **상위 목차:** [실전 의사결정 예제](../README.md) · **온톨로지 활용 비중:** 낮음 (PII 캐시 격리 거버넌스 선언 + 해석적·몬테카를로 최적화)

---

## 1. 비즈니스 질문과 관심사 분리

AI Agent 추론 비용과 응답 지연시간(P95 Latency)을 줄이기 위해 Prompt Cache, Semantic Cache, Response Cache를 도입할 때, **TTL(Time-to-Live)과 유사도 임계값(Similarity Threshold)을 어떻게 설정해야 순절감액(Net Monthly Savings)이 최대화되는가?**

- TTL이 너무 짧으면(예: 5분) 캐시 적중률이 낮아 절감 효과가 미미합니다.
- TTL이 너무 길면(예: 24시간) 정책·지식 변경 이후 오래된 응답을 반환하는 **만료 데이터(Staleness) 페널티**와 메모리 비용이 급증합니다.
- 유사도 임계값이 너무 느슨하면(예: 0.85) 서로 다른 질문을 같은 답변으로 오인하는 **오탐(False Positive) 페널티**가 폭발합니다.
- 또한 개인정보나 사용자별 주문 정보가 포함된 워크로드(`PersonalizedOrder`)가 공용 `SemanticCache`에 저장되면 타 고객 정보 유출 사고로 이어집니다.

본 예제는 월 100만 요청(캐시 미적용 LLM 비용 `$5,300.00/월`, 혼합 P95 지연 `2,040.0 ms`)을 대상으로 **구조·보안 정책**(Topology)과 **수치 시뮬레이션**(Data + NumPy)을 분리해 최적 캐시 구성을 탐색합니다.

- **`topology/` (RDF/OWL + SHACL):** `CacheLayer`, `WorkloadType`, `CachingPolicy` 구조와 `containsPII`·`sharedScope` 거버넌스 플래그만 선언합니다. SHACL 규칙으로 **`containsPII = true` 인 워크로드(`PersonalizedOrder`)가 `sharedScope = true` 인 캐시 계층(`SemanticCache` · `ResponseCache`)을 사용하는 것을 원천 차단**합니다.
- **`data/` (CSV · YAML):** 워크로드별 트래픽·반복률·토큰·지식 변경 빈도(`workload_patterns.csv`), 15개 후보 설정 그리드(`cache_configs.csv`), 모델 단가·오탐률·몬테카를로 파라미터(`params.yaml`)를 관리합니다.
- **`scripts/analyze.py` (SPARQL + NumPy):** SHACL 검증과 SPARQL 정책 추출 후, 15개 `(TTL × Similarity)` 조합에 대해 해석적 모델과 **2,000회 몬테카를로 시뮬레이션**을 수행해 최적 구성을 도출합니다.

---

## 2. 캐시 계층 격리 구조 및 최적화 흐름

```mermaid
flowchart LR
    subgraph Workloads["AI Agent 워크로드 (1M req/mo)"]
        W1["FAQ (500K · PII=false)"]
        W2["PolicyLookup (300K · PII=false)"]
        W3["PersonalizedOrder (200K · PII=true)"]
    end

    subgraph Layers["허용된 캐시 계층 (SHACL 검증)"]
        L1["PromptCache (sharedScope=false)"]
        L2["ResponseCache (sharedScope=true)"]
        L3["SemanticCache (sharedScope=true)"]
    end

    subgraph Eval["최적화 엔진 (TTL x Similarity)"]
        E1["토큰 절감액 - 인프라비 - Staleness - FP 페널티"]
        E2["Monte Carlo 2,000회 (P05 하방 리스크 검증)"]
    end

    W1 --> L1
    W1 --> L2
    W1 --> L3
    W2 --> L1
    W2 --> L2
    W2 --> L3
    W3 -->|"격리 허용"| L1
    L1 --> E1
    L2 --> E1
    L3 --> E1
    E1 --> E2
```

---

## 3. 토폴로지 · 데이터 · 실행 파이프라인

| 파일 | 역할 |
|---|---|
| [`topology/tbox.ttl`](topology/tbox.ttl) | `CacheLayer`, `WorkloadType`, `CachingPolicy` 클래스 및 `containsPII`·`sharedScope` 속성 정의 |
| [`topology/abox.ttl`](topology/abox.ttl) | 3개 캐시 계층, 3개 워크로드, 7개 허용 캐싱 정책 선언(`PersonalizedOrder`는 `PromptCache`만 허용) |
| [`topology/shapes.ttl`](topology/shapes.ttl) | PII 워크로드의 공용 캐시(`sharedScope = true`) 사용을 금지하는 SHACL Core 규칙 |
| [`data/workload_patterns.csv`](data/workload_patterns.csv) | 워크로드별 월 요청량, 반복 집중도, 평균 토큰, 기본/P95 지연, 일간 지식 변경률 |
| [`data/cache_configs.csv`](data/cache_configs.csv) | 5개 TTL(5m · 30m · 60m · 360m · 1440m) × 3개 유사도 임계값(0.85 · 0.90 · 0.95) 조합 및 페널티 단가 |
| [`data/params.yaml`](data/params.yaml) | LLM 토큰 단가, Prompt Cache 할인율(50%), 임계값별 오탐률, 몬테카를로 변동성 설정 |
| [`queries/01-extract_cache_policies.rq`](queries/01-extract_cache_policies.rq) | 워크로드별 허용 캐시 계층과 PII·공유 스코프 속성을 추출하는 SPARQL 질의 |
| [`scripts/analyze.py`](scripts/analyze.py) | SHACL 검증 → SPARQL 추출 → 15개 조합 해석적·몬테카를로 평가 → `outputs/report.json` |
| [`tests/test_example.py`](tests/test_example.py) | SHACL 통과, PII+SemanticCache 위반 차단(음성 테스트), TTL·유사도 단조성 및 최적해 불변식 검증 |

### 순절감액(Net Monthly Value) 목적함수

설정 $(\text{TTL}, \theta)$ 의 월간 순가치 $V(\text{TTL}, \theta)$ 는 워크로드 $w$ 별 토큰 절감액에서 캐시 메모리 인프라 비용, 만료 응답(Staleness) 기대 페널티, 유사도 오탐(False Positive) 기대 페널티를 차감하여 정의합니다.

$$
V(\text{TTL}, \theta) = \sum_{w} \Big( S_w^{\text{token}}(\text{TTL}, \theta) - C_w^{\text{infra}}(\text{TTL}) - C_w^{\text{stale}}(\text{TTL}, \theta) - C_w^{\text{fp}}(\text{TTL}, \theta) \Big)
$$

---

## 4. 실행 결과 (`outputs/report.json` 기준)

> 실행 명령: `python3 scripts/analyze.py` · 회귀 테스트: `pytest --import-mode=importlib tests/test_example.py` (**3 passed**) · SHACL: **PASS**

### 최적 구성 요약 (No-Cache 기준선 대비)

| 지표 | No-Cache 기준선 | 최적 구성 (`ttl60m_s095`) | 변화 |
|---|---:|---:|---:|
| **TTL / 유사도 임계값** | 미적용 | **60분 (1시간) / 0.95** | — |
| **월간 LLM 토큰 비용 / 토큰 절감액** | `$5,300.00` | 절감 `$1,952.17` | 36.83% 총절감 |
| **캐시 인프라 · 만료 · 오탐 비용 합계** | `$0.00` | `$281.18` (`$1.38` + `$173.80` + `$106.00`) | 리스크 통제 |
| **월간 순절감액 (Net Savings)** | `$0.00` | **`+$1,670.99/월` (31.53%)** | 연 `+$20,051.88` |
| **몬테카를로 2,000회 (평균 / P05 / P95)** | — | `$1,658.83` / **`$1,319.46`** / `$1,992.55` | 양(+) ROI 확률 **100.0%** |
| **혼합 P95 응답 지연시간** | `2,040.0 ms` | **`1,620.4 ms`** | **`-20.57%` 단축** |

### TTL × 유사도 임계값 주요 비교 (`15개 그리드 중 핵심 구간`)

| 설정 ID | TTL | 유사도 | Full Hit율 | 토큰 절감액 | 인프라비 | 만료 페널티 | 오탐 페널티 | 순절감액 (월) | MC P05 (하방) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `ttl5m_s095` | 5m | 0.95 | 4.7% | `$295.46` | `$0.12` | `$2.07` | `$15.14` | `+$278.14` | `+$220.09` |
| `ttl30m_s095` | 30m | 0.95 | 21.9% | `$1,320.47` | `$0.69` | `$57.47` | `$70.04` | `+$1,192.27` | `+$944.10` |
| `ttl60m_s085` | 60m | 0.85 | 43.6% | `$2,447.54` | `$1.38` | `$228.82` | `$6,251.56` | `-$4,034.22` | `-$6,412.46` |
| `ttl60m_s090` | 60m | 0.90 | 39.3% | `$2,246.71` | `$1.38` | `$206.51` | `$934.34` | `+$1,104.48` | `+$722.35` |
| **`ttl60m_s095` (최적)** | **60m** | **0.95** | **33.1%** | **`$1,952.17`** | **`$1.38`** | **`$173.80`** | **`$106.00`** | **`+$1,670.99`** | **`+$1,319.46`** |
| `ttl360m_s095` | 360m | 0.95 | 44.9% | `$2,548.20` | `$8.29` | `$1,404.63` | `$143.90` | `+$991.38` | `+$400.43` |
| `ttl1440m_s095` | 1440m | 0.95 | 44.9% | `$2,548.90` | `$33.16` | `$5,466.45` | `$143.95` | `-$3,094.66` | `-$5,390.61` |
| `ttl1440m_s085` (최악) | 1440m | 0.85 | 59.2% | `$3,210.98` | `$33.16` | `$7,196.81` | `$8,489.32` | `-$12,508.30` | `-$17,593.89` |

### 최적 구성(`ttl60m_s095`)의 워크로드별 분해

| 워크로드 | PII 포함 | 허용 캐시 계층 | Full Hit율 | Prompt Hit율 | 토큰 절감액 | 만료·오탐 비용 | 순절감액 |
|---|:---:|---|---:|---:|---:|---:|---:|
| **FAQ** | 아니오 | `prompt`, `response`, `semantic` | 44.62% | 23.64% | `$981.09` | `$103.99` | **`+$876.43`** |
| **PolicyLookup** | 아니오 | `prompt`, `response`, `semantic` | 35.95% | 22.02% | `$924.41` | `$175.81` | **`+$747.93`** |
| **PersonalizedOrder** | **예** | **`prompt_cache` 전용** | 0.00% | 20.75% | `$46.68` | `$0.00` | **`+$46.63`** |

---

## 5. PM 의사결정 요약 및 온톨로지 적용 비교

### ① PM 캐시 운영 인사이트

1. **적중률(Hit Rate) 극대화는 함정**: `ttl1440m_s085`는 Full Hit율이 59.2%로 가장 높지만, 만료 페널티(`$7,196.81`)와 오탐 페널티(`$8,489.32`)가 토큰 절감액(`$3,210.98`)을 압도해 월 **`-$12,508.30` 순손실**을 냅니다.
2. **유사도 임계값은 보수적으로(`0.95`)**: 0.90에서 0.95로 높이면 Full Hit율은 6.2%p 감소하지만 오탐 페널티가 `$934.34`에서 `$106.00`으로 88.7% 급감해 순절감액이 오히려 `+$566.51/월` 증가합니다.
3. **PII 워크로드는 Prompt Prefix Cache만 적용**: `PersonalizedOrder`는 공용 캐시를 차단하더라도 시스템 프롬프트 프리픽스 캐시만으로 보안 사고 위험 `0` 상태에서 월 `$46.63`을 안전하게 절감합니다.

### ② 온톨로지 적용 vs 단순 CSV/Python 비교

이 예제의 온톨로지 활용 비중은 **낮음**입니다. 문제의 본질은 연속 파라미터(TTL·유사도 임계값)에 대한 확률적 시뮬레이션이기 때문입니다.

| 관점 | 온톨로지(얇은 정책 가드) + CSV/NumPy | 단순 CSV + Python 스크립트 |
|---|---|---|
| **유리한 상황** | 보안·컴플라이언스 감사에서 **PII 워크로드가 공용 Semantic Cache에 연결될 수 없음을 선언적 규칙(SHACL)으로 증명**해야 할 때 | 캐시 TTL·임계값 민감도 분석을 빠르게 수행하는 성능 튜닝 실험 |
| **장점** | `shapes.ttl`이 PII 유출 구성을 배포 전 단계에서 결정적으로 차단하고, 실험 파라미터는 `data/`에서 독립 튜닝 가능 | 온톨로지 없이 NumPy 그리드 탐색만으로 핵심 순절감액 곡선을 즉시 산출 가능 |
| **주의점** | TTL·유사도 최적화 자체는 그래프 추론이 아니라 수치 계산이므로 온톨로지를 PII·스코프 거버넌스에만 얇게 한정해야 함 | PII 예외 처리를 시뮬레이션 코드 내부 `if workload == "order"` 로만 막아두면 신규 PII 워크로드 추가 시 누락 위험이 큼 |

---

## 6. 실행 방법

```bash
cd infra-architecture-study-note/notes/02-examples/07-cache_strategy_optimization
python3 scripts/analyze.py
pytest --import-mode=importlib tests/test_example.py
```
