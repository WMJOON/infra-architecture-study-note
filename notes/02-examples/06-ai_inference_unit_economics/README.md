# 06. AI Agent Inference Unit Economics — 활동기준원가계산(ABC) 기반 건당 원가 및 수익성 분석

> **상위 목차:** [실전 의사결정 예제](../README.md) · [학습 노트 목차](../../README.md) · **온톨로지 활용 비중:** 중간 (업무-모델-도구 구조 선언 + 행렬 집계)

---

## 1. 비즈니스 질문과 관심사 분리

AI Agent SaaS 제품에서 전체 평균 마진율(Blended Margin)만 보면 수익성이 건전해 보일 수 있습니다. 그러나 업무 유형마다 사용하는 LLM 티어, 입출력 토큰량, 외부 도구(Tool Call) 호출 횟수, 그리고 **인간 상담원 에스컬레이션 비율**이 크게 다릅니다.

본 예제는 기업 고객 1,000개사(월 ARPU `$350`, 월 총매출 `$350,000`, 월 100만 요청, 요청당 배분 매출 `$0.35`, 공통 고정 플랫폼 원가 `$25,000/월`)를 기준으로 3개 업무 유형의 단위 경제성(Unit Economics)을 분해하며, **구조(Topology)와 운영 수치(Data)를 엄격히 분리**합니다.

- **`topology/` (RDF/OWL + SHACL):** `TaskType → ModelTier` 및 `TaskType → ActivityDriver → ToolCall` 의 순수 구조 관계와 조인 키만 선언합니다. 단가와 월간 트래픽 수치는 TTL에 넣지 않습니다.
- **`data/` (CSV):** 업무별 요청량·토큰량·에스컬레이션율(`task_metrics.csv`), 모델 토큰 단가·도구 호출 단가·ARPU·고정 플랫폼 원가(`pricing.csv`)를 정형 데이터로 관리합니다.
- **`scripts/analyze.py` (SPARQL + NumPy):** SPARQL로 추출한 업무-모델-도구 토폴로지에 외부 CSV를 조인하고, 4대 원가 동인 행렬로 건당 원가·공헌이익·매출총이익을 계산합니다.

---

## 2. ABC 원가 배부 흐름 및 건당 원가 비교

```mermaid
flowchart LR
    subgraph Drivers["활동 원가 동인 (Activity Drivers)"]
        D1["LLM 토큰 사용량 (Model Tier)"]
        D2["외부 Tool API 호출 (RAG · CRM · Policy)"]
        D3["인프라 오버헤드 (세션 · 캐시 · 로깅)"]
        D4["인간 에스컬레이션 (비율 x 건당 인건비)"]
    end

    subgraph Tasks["AI Agent 업무 유형 (1M req/mo)"]
        T1["Simple FAQ (60% · 600K)"]
        T2["Order Inquiry (30% · 300K)"]
        T3["Complex Claim (10% · 100K)"]
    end

    D1 --> T1
    D1 --> T2
    D1 --> T3
    D2 --> T2
    D2 --> T3
    D3 --> T1
    D3 --> T2
    D3 --> T3
    D4 --> T1
    D4 --> T2
    D4 --> T3
```

```mermaid
xychart-beta
    title "AI Agent 업무 유형별 건당 총원가 비교 (USD / Request)"
    x-axis ["Simple FAQ", "Order Inquiry", "Complex Claim"]
    y-axis "건당 원가 (USD)" 0 --> 1.2
    bar [0.05077, 0.25175, 1.10950]
```

---

## 3. 토폴로지 · 데이터 · 실행 파이프라인

| 파일 | 역할 |
|---|---|
| [`topology/tbox.ttl`](topology/tbox.ttl) | `ServiceEconomics`, `ModelTier`, `TaskType`, `ToolCall`, `ActivityDriver` 클래스 및 조인 키 속성 정의 |
| [`topology/abox.ttl`](topology/abox.ttl) | 3개 LLM 티어(Lite/Mid/Frontier), 5개 Tool API, 5개 Activity Driver, 3개 업무 유형의 순수 구조 선언 |
| [`topology/shapes.ttl`](topology/shapes.ttl) | 업무-서비스-모델-도구 참조 무결성과 필수 조인 키(`taskKey`, `modelKey`, `toolKey`, `driverKey`) SHACL 검증 |
| [`data/task_metrics.csv`](data/task_metrics.csv) | 업무별 월간 요청량, 입출력 토큰 수, 인프라 오버헤드, 에스컬레이션율·단가, 건당 배분 매출 |
| [`data/pricing.csv`](data/pricing.csv) | 서비스 ARPU·고정 COGS, 모델 티어별 1M 토큰 단가, Tool API 호출 단가, Activity Driver 호출 횟수 |
| [`queries/01-extract_task_costs.rq`](queries/01-extract_task_costs.rq) | 업무 유형별 모델 티어 및 선택적(`OPTIONAL`) 도구 호출 토폴로지 키를 추출하는 SPARQL 질의 |
| [`scripts/analyze.py`](scripts/analyze.py) | SHACL 검증 → SPARQL 구조 추출 → CSV 조인 → NumPy ABC 원가·공헌이익·매출총이익 계산 → `outputs/report.json` |
| [`tests/test_example.py`](tests/test_example.py) | SHACL 통과, 건당 원가 순서(`Simple < Order < Complex`), 공헌이익·매출총이익 정합성 회귀 검증 |

### ABC 건당 원가 수식

업무 유형 $i$ 의 요청당 총 변동원가 $u_i$ 는 4개 활동 원가의 합으로 정의합니다.

$$
u_i = \underbrace{\frac{T_{i,\text{in}} \cdot p_{m,\text{in}} + T_{i,\text{out}} \cdot p_{m,\text{out}}}{10^6}}_{\text{LLM 토큰 원가}} + \underbrace{\sum_{j \in J_i} n_{i,j} \cdot c_j}_{\text{도구 호출 원가}} + \underbrace{o_i}_{\text{인프라 오버헤드}} + \underbrace{e_i \cdot h_i}_{\text{에스컬레이션 기대원가}}
$$

---

## 4. 실행 결과 (`outputs/report.json` 기준)

> 실행 명령: `python3 scripts/analyze.py` · 회귀 테스트: `pytest --import-mode=importlib tests/test_example.py` (**2 passed**) · SHACL: **PASS**

### 업무 유형별 건당 원가 및 공헌이익 분해

| 업무 유형 | 모델 티어 | 월간 비중 | LLM 토큰 (USD) | 도구 호출 (USD) | 인프라 (USD) | 에스컬레이션 (USD) | 건당 총원가 (USD) | 건당 매출 (USD) | 건당 공헌이익 (USD) | 공헌이익률 (%) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Simple FAQ** | Lite | 60.0% | 0.00027 | 0.00000 | 0.00050 | 0.05000 | **0.05077** | 0.35000 | **+0.29923** | **+85.49%** |
| **Order Inquiry (Tool Call)** | Mid | 30.0% | 0.00525 | 0.00500 | 0.00150 | 0.24000 | **0.25175** | 0.35000 | **+0.09825** | **+28.07%** |
| **Complex Claim (RAG + Reasoning)** | Frontier | 10.0% | 0.09750 | 0.01600 | 0.00600 | 0.99000 | **1.10950** | 0.35000 | **-0.75950** | **-217.00%** |

### 서비스 전체 월간 손익 및 원가 동인 요약

| 지표 | 금액 (USD/month) | 비중 / 비율 | 비고 |
|---|---:|---:|---|
| **월간 총매출 (1,000 accounts x `$350` ARPU)** | **350,000.00** | 100.00% | 요청당 평균 배분 매출 `$0.35` |
| 총 변동 활동원가 (Variable ABC Cost) | 216,937.00 | 61.98% | 요청당 혼합 원가 `$0.21694` |
| └ 인간 에스컬레이션 원가 | 191,000.00 | **88.04%** (변동비 내) | 전체 원가의 절대적 지배 요인 |
| └ LLM 토큰 원가 | 11,487.00 | 5.30% (변동비 내) | 단순 토큰 최적화만으로는 한계 |
| └ 도구 호출(Tool API) 원가 | 3,100.00 | 1.43% (변동비 내) | RAG/CRM/Policy API 호출 합계 |
| └ 인프라 오버헤드 | 1,350.00 | 0.62% (변동비 내) | 세션·캐시·로깅 |
| **공헌이익 (Contribution Margin)** | **133,063.00** | **38.02%** | 매출 - 총 변동 활동원가 |
| 공통 고정 플랫폼 원가 (Fixed Platform COGS) | 25,000.00 | 7.14% | 공통 클라우드·모니터링 고정비 |
| **매출총이익 (Gross Margin)** | **108,063.00** | **30.88%** | 전통 SaaS(70%+) 대비 낮은 마진 |

---

## 5. PM 의사결정 요약과 온톨로지 적용 트레이드오프

### ① PM 가격 정책 및 수익성 시사점

1. **균일 요금제(Flat-rate)의 교차 보조 위험**: 전체 평균으로는 공헌이익률 38.02%(매출총이익률 30.88%)로 흑자이지만, **Complex Claim은 1건 처리할 때마다 `$0.7595`의 적자(-217.0%)** 가 발생합니다. Simple FAQ의 흑자(월 `+$179,538`)가 Complex Claim의 적자(월 `-$75,950`)를 메우는 구조이므로, 고난도 업무 비중이 높은 대형 고객이 유입되면 서비스 전체가 적자로 전환됩니다.
2. **토큰 단가 협상보다 에스컬레이션율(Deflection Rate) 개선이 16배 중요**: 월 변동원가 `$216,937` 중 LLM 토큰 비용은 `$11,487`(5.3%)에 불과한 반면, **인간 에스컬레이션 비용이 `$191,000`(88.0%)** 을 차지합니다. Complex Claim의 에스컬레이션율을 22%에서 12%로 10%p만 낮춰도 월 **`$45,000`** 이 절감되어 매출총이익률이 30.88%에서 43.7%로 급등합니다.
3. **권장 과금(Pricing) 구조**: 단일 좌석/요청 정액제 대신 **업무 티어별 크레딧 차감제**(예: Simple FAQ 1크레딧, Order Inquiry 3크레딧, Complex Claim 10크레딧) 또는 **성공적 자동 해결(Resolved Ticket) 기반 성과 과금**으로 전환해야 원가와 매출의 정합성을 확보할 수 있습니다.

### ② 온톨로지 적용 vs 단순 CSV/Python 비교

| 관점 | 온톨로지 구조 + 외부 CSV/NumPy | 단순 CSV + Python 스크립트 |
|---|---|---|
| **유리한 상황** | 업무 유형·멀티스텝 Tool 체인·모델 티어가 수십 개로 늘어나고, **권한 감사·장애 영향 분석과 동일한 서비스 그래프를 공유**할 때 | 업무 3~5개 수준의 단발성 단가표·마진 시뮬레이션 |
| **장점** | SHACL이 모델 미지정 업무나 끊어진 Tool 참조를 사전 차단하고, 단가·볼륨 변경 시 `data/*.csv`만 교체해 재계산 가능 | 스키마 정의 없이 판다스/엑셀로 즉시 집계 가능 |
| **주의점** | 업무-도구 관계가 단순 고정형이라면 TBox/SHACL 유지가 과잉 설계가 될 수 있음 | 업무별 도구 매핑이 코드에 하드코딩되면 신규 Tool 추가 시 원가 누락 위험이 커짐 |
