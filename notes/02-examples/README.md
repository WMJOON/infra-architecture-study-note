# 실전 의사결정 예제 (`notes/02-examples/`)

> **상위 목차:** [notes/README.md](../README.md) · [루트 README.md](../../README.md) · [학습 로드맵](../../docs/01-학습_로드맵.md)

**네트워크·보안·시스템 형상(Topology)은 온톨로지(RDF/OWL · SHACL · SPARQL)로 선언하고, 시간에 따라 변하는 트래픽·가격·사용량 데이터와 정량 계산은 CSV/YAML + NumPy/SciPy에서 수행**해 AI Product Manager의 의사결정을 지원하는 통합 예제 모음입니다.

---

## 1. 공통 아키텍처와 기술별 책임 분리

모든 데이터를 RDF에 넣지 않고 **형상(구조적 맥락)과 운영 데이터(수치 계산)를 분리**하는 것이 핵심 원칙입니다.

```mermaid
flowchart TD
    A["네트워크 · 시스템 형상<br>(RDF / OWL)"] --> B["SHACL 구조 · 정책 검증"]
    B --> C["SPARQL 관계 · 경로 추출"]
    C --> D["Graph / Matrix 변환"]
    E["운영 트래픽 · 사용량 (CSV/Parquet)"] --> F["수치 연산 엔진 (NumPy / SciPy)"]
    G["버전별 가격표 (CSV/YAML)"] --> F
    D --> F
    F --> H["비용 산출 · 최적화 · 시뮬레이션"]
    H --> I["PM 의사결정"]
```

| 구분 | 담당 기술 | 표현 및 처리 대상 |
|---|---|---|
| **시스템 형상** | RDF / OWL (`topology/`) | Node, Link, Subnet, Region, AZ, BillingResource, Policy |
| **구조 검증** | SHACL (`shapes.ttl`) | 연결 관계, 필수 속성, 참조 정합성, 보안 정책 제약 |
| **관계 추출** | SPARQL (`queries/*.rq`) | 통신 경로, 서비스 의존성, 비인가 접근 경로 |
| **그래프 분석** | NetworkX / BFS·DFS | 도달 가능성, 다중 홉 우회 경로, 장애 전파 |
| **운영 · 가격 데이터** | CSV / YAML (`data/`) | 시계열 트래픽, 사용량, 버전별 단가, 시나리오 |
| **수치 연산 · 최적화** | NumPy · SciPy (`scripts/`) | Path-Link 행렬 연산, LP/MILP 최적화, 대기행렬·몬테카를로 |
| **회귀 검증** | pytest (`tests/`) | SHACL 통과 · 수식·최적화 불변조건 자동 테스트 |

---

## 2. 4트랙 16개 예제 로드맵 (학습 우선순위 및 온톨로지 비중)

> **핵심 원칙:** 보안, 개인정보 보호, 권한 및 책임체계를 통해 **시스템이 운영될 수 있는 조건을 먼저 정의**한다. 이후 해당 제약조건을 충족하는 대안 중에서 **비용과 수익성을 최적화**한다.
>
> **학습 우선순위:** AI Product Manager 및 Product Designer 관점에서 **Track A**(보안·거버넌스)와 **Track B**(인프라 비용·수익성)를 **핵심 학습 영역**으로 우선 학습하고, **Track C**(성능·자원 배분)와 **Track D**(운영 안정성·품질)는 필요에 따라 참고하는 **심화 학습 영역**으로 활용한다.

모든 예제에 동일한 수준의 온톨로지 모델링을 강제하지 않고, **문제 성격에 맞는 온톨로지 활용 비중(높음 · 중간 · 낮음)** 과 분석 기법을 선택합니다.

### Track A. 보안 및 거버넌스 (`01~04`) — 핵심 학습 영역

| No. | 예제 | 핵심 의사결정 | 온톨로지 비중 | 핵심 계산 방식 | 상태 |
|---|---|---|---|---|---|
| **01** | [01-network_reachability](01-network_reachability/README.md) | 베스천 우회 및 비인가 접근 경로($R - P$) 탐색 | **높음** | SPARQL · 다중 홉 그래프 도달성 · SHACL | 완료 |
| **02** | [02-agent_delegation_iam](02-agent_delegation_iam/README.md) | AI Agent 최소 권한 및 위임 범위(Mandate) 위반 검증 | **높음** | 정책 추론 · SPARQL · SHACL | 완료 |
| **03** | [03-data_flow_privacy](03-data_flow_privacy/README.md) | 개인정보(PII)의 저장·전송·국외 처리 및 DPA 경로 검증 | **높음** | 데이터 계보 · SPARQL · SHACL 제약 검증 | 완료 |
| **04** | [04-multi_tenant_isolation](04-multi_tenant_isolation/README.md) | 고객사 간 데이터·실행 환경 격리 위반 검증 | **높음** | 교차 접근 경로 분석 · SPARQL · SHACL | 완료 |

### Track B. 인프라 비용 및 수익성 (`05~08`) — 핵심 학습 영역

| No. | 예제 | 핵심 의사결정 | 온톨로지 비중 | 핵심 계산 방식 | 상태 |
|---|---|---|---|---|---|
| **05** | [05-network_traffic_cost](05-network_traffic_cost/README.md) | 네트워크 구성별 월간 트래픽 운영 비용 비교 | **중간** | 형상 → Path-Link 행렬 연산 ($C = p^{\top} H^{\top} d + F$) | 완료 |
| **06** | [06-ai_inference_unit_economics](06-ai_inference_unit_economics/README.md) | AI Agent 업무 유형별 건당 원가 및 수익성 | **낮음** | 활동기준원가계산(ABC) | 완료 |
| **07** | [07-gpu_vs_external_api](07-gpu_vs_external_api/README.md) | 자체 GPU 추론 서버 vs 외부 API 손익분기점 (05↔07 네트워크 통합 BEP 포함) | **낮음** | 손익분기점(BEP) · 가동률·네트워크 민감도 | 완료 |
| **08** | [08-finops_cost_attribution](08-finops_cost_attribution/README.md) | 고객사·기능·Agent별 비용 귀속 및 공헌이익 | **중간** | 집계 · 직접비/공통비 ABC 배부 | 완료 |

### Track C. 성능 및 자원 배분 (`09~12`) — 심화 학습 영역

| No. | 예제 | 핵심 의사결정 | 온톨로지 비중 | 핵심 계산 방식 | 상태 |
|---|---|---|---|---|---|
| **09** | [09-capacity_planning](09-capacity_planning/README.md) | 예상 피크 트래픽에 필요한 서버·GPU 수량 산정 | **낮음** | $M/M/c$ 대기행렬 · 몬테카를로 | 완료 |
| **10** | [10-model_routing_optimization](10-model_routing_optimization/README.md) | 비용·정확도·지연 제약 기반 모델 티어 배분 | **중간** | 선형계획법(LP · `scipy.optimize.linprog`) | 완료 |
| **11** | [11-cache_strategy_optimization](11-cache_strategy_optimization/README.md) | 캐시(Semantic/Prompt) 도입 비용·성능 개선 | **낮음** | 확률 · 민감도 · 몬테카를로 시뮬레이션 | 완료 |
| **12** | [12-scaling_resource_allocation](12-scaling_resource_allocation/README.md) | 시간대별 수요 변동에 따른 자원 증설·축소 계획 | **낮음** | 24h 수요 프로파일 · MILP 정수계획법 | 완료 |

### Track D. 운영 안정성 및 품질 (`13~16`) — 심화 학습 영역

| No. | 예제 | 핵심 의사결정 | 온톨로지 비중 | 핵심 계산 방식 | 상태 |
|---|---|---|---|---|---|
| **13** | [13-dependency_blast_radius](13-dependency_blast_radius/README.md) | 서비스 장애 발생 시 Hard/Soft 전파 및 SPOF 매출 영향 분석 | **높음** | SPARQL · BFS 그래프 탐색 · 장애 전파 | 완료 |
| **14** | [14-availability_reliability_cost](14-availability_reliability_cost/README.md) | 가용성 목표와 인프라 이중화 비용 결정 | **중간** | 직렬·병렬 신뢰성 모델 · 몬테카를로 | 완료 |
| **15** | [15-transaction_consistency](15-transaction_consistency/README.md) | 분산 업무 처리 실패 및 중복 실행 방지 | **중간** | Saga 상태 전이 · 불변조건(SHACL) · 시뮬레이션 | 완료 |
| **16** | [16-agent_workflow_optimization](16-agent_workflow_optimization/README.md) | 실행 이력 기반 비용·품질·속도 개선 | **중간** | DAG 임계경로 · 트레이스 통계 · 파레토 최적화 | 완료 |

---

## 3. 표준 폴더 템플릿 (예제 05 기준)

```text
NN-example_name/
├── README.md              # 문제 정의, 형상·행렬 설명, 실행 결과표·차트, 온톨로지 적용 트레이드오프
├── topology/              # (또는 ontology/) 순수 형상·제약 (tbox.ttl, abox.ttl, shapes.ttl)
├── data/                  # 시간에 따라 변하는 운영·트래픽·가격·시나리오 데이터 (*.csv, *.yaml)
├── queries/               # SPARQL 관계·경로 추출 질의 (*.rq)
├── scripts/               # 검증 · 추출 · 행렬/수치 연산 실행 스크립트
├── tests/                 # pytest 회귀 테스트
└── outputs/               # 실행 산출물 (report.json)
```
