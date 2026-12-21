# 16. AI Agent 워크플로우 실행 이력 기반 최적화 (`16-agent_workflow_optimization`)

> **상위 목차:** [실전 의사결정 예제](../README.md) · **온톨로지 활용 비중:** 중간 (워크플로우 DAG 의존성·허용 모델 티어·캐시 가능성 구조 선언 + SHACL 순환 검증 + 트레이스 분석·Critical Path DP)

---

## 1. 비즈니스 질문과 관심사 분리

엔터프라이즈 AI Agent 고객지원 워크플로우(월 200,000건, 6단계: `IntentClassify` → `RetrievePolicy` → `RetrieveOrder` → `VerifyCompliance` → `DraftResponse` → `QualityReview`)가 현재 모든 단계를 **순차 실행 + Large LLM 단일 티어 + 단순 재시도(Blind Retry)** 로 운영되고 있습니다. **실제 실행 트레이스(`traces.csv`)와 데이터 의존성 DAG를 결합할 때, 품질 SLA(94.0% 이상)를 지키면서 응답 지연시간과 월간 추론 비용을 파레토 최적으로 얼마나 줄일 수 있는가?**

이 예제는 **워크플로우 의존성·정책 구조(Topology)** 와 **실행 트레이스·단가·최적화 옵션(Data)** 을 분리합니다.
- **`topology/` (RDF/OWL + SHACL):** `Workflow`, `WorkflowStep`, `ToolCall`, `DataDependency`(`dependsOn` DAG 엣지), `ModelTier`(`eligibleTier` 허용 정책), `cacheablePrompt` 플래그만 선언합니다. 지연시간·토큰 수·단가·품질은 TTL에 넣지 않습니다. SHACL(`WorkflowStepShape`)은 `dependsOn+` SPARQL 제약으로 DAG 순환(Cycle)을 자동 차단합니다.
- **`data/traces.csv` & `data/optimization_options.yaml`:** 500개 실행 트레이스(3,000개 스팬)의 실측 지연시간·재시도 지연·입출력 토큰·실패율과 모델 티어별 단가·지연 배수·품질 통과율·SLA(94.0%)를 정형 데이터로 관리합니다.
- **`scripts/analyze.py` (pySHACL + SPARQL + Critical Path DP):** SPARQL로 진정한 데이터 의존성 DAG와 허용 티어를 추출해 **병렬화 가능 그룹(`RetrievePolicy`, `RetrieveOrder`)** 을 도출하고, 트레이스 병목·재시도 낭비 분석 및 3개 최적화 플랜(Baseline → Plan A → Plan B)의 비용·지연·품질 파레토 개선을 계산합니다.

---

## 2. 워크플로우 데이터 의존성 DAG 및 최적화 구조

기존 Baseline은 6단계를 모두 순차 실행하지만, SPARQL로 추출한 `wf:dependsOn` DAG에서는 **`RetrievePolicy`와 `RetrieveOrder`가 서로 독립(둘 다 `IntentClassify`에만 의존)** 이므로 병렬 실행이 가능합니다.

```mermaid
flowchart LR
    S1["IntentClassify<br>(Plan B: Small + Cache)"]
    S2["RetrievePolicy<br>(Plan B: Small + Cache)"]
    S3["RetrieveOrder<br>(Plan B: Small / No Cache)"]
    S4["VerifyCompliance<br>(Plan B: Medium + Cache)"]
    S5["DraftResponse<br>(Plan B: Large + Cache)"]
    S6["QualityReview<br>(Plan B: Small + Cache)"]

    S1 -->|"intent_category"| S2
    S1 -->|"order_id_entity"| S3
    S2 -->|"policy_clauses"| S4
    S3 -->|"order_status_record"| S4
    S4 -->|"compliance_verdict"| S5
    S5 -->|"draft_reply_text"| S6

    style S2 fill:#e6f7ff,stroke:#0077cc,stroke-width:2px
    style S3 fill:#e6f7ff,stroke:#0077cc,stroke-width:2px
    style S5 fill:#fff0e6,stroke:#cc5500,stroke-width:2px
```

---

## 3. 트레이스 병목 진단 및 3개 플랜 파레토 비교 (`outputs/report.json`)

> 실행 명령: `python3 scripts/analyze.py` · 회귀 테스트: `pytest --import-mode=importlib tests/test_example.py` (**4 passed**) · SHACL: **PASS**

### ① 실측 트레이스 스팬 진단 (`data/traces.csv`, 500 Traces / 3,000 Spans)

| 단계 (`step_key`) | 평균 기본 지연 | 평균 재시도 지연 | **평균 총 지연** | P95 총 지연 | 재시도율 | 재시도 지연 비중 | 평균 입력/출력 토큰 |
|---|---:|---:|---:|---:|---:|---:|---:|
| `IntentClassify` | 480.10 ms | 37.66 ms | 517.76 ms | 787.92 ms | 5.40% | 7.27% | 597 / 79 |
| `RetrievePolicy` | 912.67 ms | 138.46 ms | 1,051.14 ms | 2,061.71 ms | 12.20% | 13.17% | 1,806 / 221 |
| **`RetrieveOrder`** | 770.60 ms | **212.94 ms** | 983.54 ms | 2,005.41 ms | **19.60%** | **21.65%** | 901 / 159 |
| `VerifyCompliance` | 1,151.62 ms | 78.96 ms | 1,230.58 ms | 2,008.34 ms | 6.20% | 6.42% | 2,588 / 321 |
| **`DraftResponse`** | 1,852.39 ms | 74.29 ms | **1,926.68 ms** | **2,618.80 ms** | 5.00% | 3.86% | 3,395 / 654 |
| `QualityReview` | 741.46 ms | 44.63 ms | 786.09 ms | 1,220.54 ms | 5.40% | 5.68% | 2,201 / 179 |

- **최대 지연 병목 스팬:** `DraftResponse` (평균 1,926.68 ms)
- **최대 재시도 낭비 스팬:** `RetrieveOrder` (재시도율 19.60%, 스팬 지연의 **21.65%** 가 단순 재시도 대기)

### ② 3개 최적화 플랜 파레토 비교 (월 200,000 워크플로우 기준)

| 최적화 플랜 | 평균 E2E 지연 | 평균 지연 절감 | P95 E2E 지연 | 건당 비용 | **월간 비용 (`$/mo`)** | 비용 절감 | E2E 품질 | 품질 SLA ($\ge 94\%$) |
|---|---:|---:|---:|---:|---:|---:|---:|:---:|
| **Baseline** (순차 · All-Large · Blind Retry) | 6,495.78 ms | — | 11,709.66 ms | `$0.089428` | **`$17,885.59`** | — | 96.84% | PASS |
| **Plan A** (병렬 DAG · All-Large · Smart Retry) | 5,269.14 ms | -18.88% | 7,635.13 ms | `$0.084360` | **`$16,872.05`** | -5.67% | 96.84% | PASS |
| **Plan B** (병렬 DAG · 티어 최적화 · Smart Retry · Cache) | **2,796.24 ms** | **-56.95%** | **3,936.95 ms** | **`$0.022818`** | **`$4,563.69`** | **-74.48%** | **94.72%** | **PASS** |

```mermaid
xychart-beta
    title "최적화 플랜별 월간 비용(USD/mo) 및 평균 지연시간(ms) 개선"
    x-axis ["Baseline", "Plan A (Parallel+Retry)", "Plan B (Full Pareto)"]
    y-axis "월간 비용 (USD/mo)" 0 --> 20000
    bar [17886, 16872, 4564]
```

### PM · 아키텍처 핵심 인사이트

1. **품질 손실 없는 1차 개선 (Plan A):** 모델 티어를 전혀 낮추지 않고도 DAG 병렬화(`RetrievePolicy` + `RetrieveOrder`)와 Smart Retry(재시도 낭비 65% 절감)만으로 품질을 **96.84%** 그대로 유지하면서 **P95 지연시간을 34.80%**(11.71초 → 7.64초), 월 비용을 **`$1,013.54/mo`** 절감합니다.
2. **파레토 최적 달성 (Plan B):** 온톨로지의 `wf:eligibleTier` 허용 범위 안에서 핵심 생성 단계(`DraftResponse`)만 Large로 유지하고 `VerifyCompliance`는 Medium, 나머지 4단계는 Small로 배치한 뒤 `cacheablePrompt=true` 단계에 Prompt Cache를 적용하면, 품질 SLA(**94.72% ≥ 94.0%**)를 충족하면서 **월 `$13,321.90` (74.48%) 비용 절감** 과 **평균 지연 56.95% · P95 지연 66.38% 단축** 을 동시에 달성합니다.
3. **Critical Path 이동 현상:** Plan A에서는 `RetrievePolicy`(961.13 ms)가 `RetrieveOrder`(845.13 ms)보다 느려 Critical Path였지만, Plan B에서 `RetrievePolicy`는 Prompt Cache 적용으로 263.75 ms로 줄고 캐시 불가(`cacheablePrompt=false`)인 `RetrieveOrder`가 270.44 ms가 되면서 **Critical Path가 `RetrieveOrder`로 이동** 합니다. 다음 최적화 과제는 ERP API 응답 캐싱입니다.

---

## 4. 온톨로지 적용 vs 단순 CSV/Python 비교

이 예제의 온톨로지 활용 비중은 **중간** 입니다.

| 관점 | 온톨로지 (RDF/OWL + SHACL) + 트레이스 분석 | 단순 CSV + Python 스크립트 |
|---|---|---|
| **유리한 상황** | 워크플로우가 수십 개 스팬으로 커지고, "어떤 단계가 실제로 어떤 산출물(`DataDependency`)에 의존하는지", "규정·난이도상 어떤 단계가 Small 티어를 허용(`eligibleTier`)하는지"를 **실행 정책과 아키텍처 문서의 단일 진실 원천(SSOT)** 으로 유지해야 할 때 | 고정된 5~6단계 파이프라인의 1회성 트레이스 로그 집계와 비용 시뮬레이션만 수행할 때 |
| **장점** | SHACL SPARQL 제약으로 순환 의존(`dependsOn+`)을 자동 차단하고, 최적화 스크립트가 `eligibleTier`·`cacheablePrompt` 제약을 그래프에서 직접 읽어 정책 위반 플랜을 코드 수준에서 원천 차단 | 트레이스 CSV 집계(`pandas`/`numpy`)와 DAG 사전 정의만으로 가장 빠르게 분석 프로토타입을 작성 가능 |
| **주의점 (중간 비중인 이유)** | 스팬별 지연 분포(P95), 재시도율, 토큰 단가, 파레토 시뮬레이션은 시계열·수치 분석 영역이므로 `data/traces.csv`와 Python/NumPy가 맡고, 온톨로지는 **DAG 의존성·허용 티어·캐시 가능성 제약** 만 얇게 관리하는 것이 최적 | 허용 모델 티어나 캐시 가능 여부를 Python 딕셔너리에 하드코딩하면, 단계가 추가되거나 보안 정책이 바뀔 때 잘못된 다운그레이드(예: `DraftResponse`를 Small로 강등)가 실수로 반영될 위험이 큼 |

---

## 5. 실행 및 테스트 방법

```bash
python3 scripts/analyze.py
pytest --import-mode=importlib tests/test_example.py -v
```
