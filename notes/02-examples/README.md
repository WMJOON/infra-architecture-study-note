# 실전 의사결정 예제 (`notes/02-examples/`)

> **상위 목차:** [notes/README.md](../README.md) · [루트 README.md](../../README.md) · [학습 로드맵](../../docs/01-학습_로드맵.md)

**온톨로지(OWL/RDF · SHACL · SPARQL)로 시스템 구조와 제약을 선언하고, Python · 통계 · 경영과학(SciPy)으로 비용·성능·보안 위험을 정량화해 AI Product Manager의 의사결정을 지원하는 통합 예제 모음**입니다.

---

## 1. 공통 예제 아키텍처와 기술별 책임 분리

```mermaid
flowchart TD
    A["비즈니스 요구사항"] --> B["시스템 구조 온톨로지 (TBox)"]
    C["운영 데이터 및 가격 정보"] --> D["ABox (개별 사실)"]
    B --> D
    D --> E["SHACL Validation (정합성 검증)"]
    E --> F["SPARQL / Graph Analysis (관계 추출)"]
    F --> G["통계 분석 / 경영과학 (SciPy · Monte Carlo)"]
    G --> H["대안별 비용 · 성능 · 위험 비교"]
    H --> I["PM 의사결정"]
```

| 기술 | 책임 |
|---|---|
| **OWL / RDF** | 개념, 관계, 시스템 구조 및 가격·정책 규칙 정의 (`ontology/tbox.ttl`, `abox.ttl`) |
| **SHACL** | 데이터 형태 및 선언된 도메인 제약 검증 (`ontology/shapes.ttl`) |
| **SPARQL** | 그래프 관계 탐색 및 분석 대상 추출 (`queries/*.rq`) |
| **Python · NumPy · SciPy** | 수치 계산, 대기행렬·몬테카를로 시뮬레이션, 선형계획법(LP) 최적화 (`scripts/analyze.py`) |
| **pytest** | SHACL 통과 · 핵심 계산 불변조건 회귀 테스트 (`tests/test_example.py`) |
| **Markdown · Mermaid** | 대안 비교표와 차트를 통한 PM 의사결정 결과 전달 (`README.md`) |

---

## 2. 4트랙 16개 예제 로드맵

### Track A. 인프라 비용 및 수익성

| No. | 예제 | 핵심 의사결정 | 분석 방법 | 상태 |
|---|---|---|---|---|
| **01** | [01-network_traffic_cost](01-network_traffic_cost/README.md) | 네트워크 구성별 월간 트래픽 운영 비용 비교 | 그래프 경로 · 전송량 계산 | 완료 |
| **02** | [02-ai_inference_unit_economics](02-ai_inference_unit_economics/README.md) | AI Agent 업무 유형별 건당 원가 및 수익성 | 활동기준원가계산(ABC) | 완료 |
| **03** | [03-gpu_vs_external_api](03-gpu_vs_external_api/README.md) | 자체 GPU 추론 서버 vs 외부 API 손익분기점 | 손익분기점(BEP) · 민감도 | 완료 |
| **04** | `04-finops_cost_attribution` | 고객사·기능·Agent별 비용 귀속 및 공헌이익 | 직접비·공통비 배분 | 예정 |

### Track B. 성능 및 자원 배분

| No. | 예제 | 핵심 의사결정 | 분석 방법 | 상태 |
|---|---|---|---|---|
| **05** | [05-capacity_planning](05-capacity_planning/README.md) | 예상 피크 트래픽에 필요한 서버·GPU 수량 산정 | $M/M/c$ 대기행렬 · 몬테카를로 | 완료 |
| **06** | [06-model_routing_optimization](06-model_routing_optimization/README.md) | 비용·정확도·지연 제약 기반 모델 티어 배분 | 선형계획법(LP · `scipy.optimize.linprog`) | 완료 |
| **07** | `07-cache_strategy_optimization` | 캐시(Semantic/Prompt) 도입 비용·성능 개선 | 민감도 분석 · 시뮬레이션 | 예정 |
| **08** | `08-scaling_resource_allocation` | 시간대별 수요 변동에 따른 자원 증설·축소 계획 | 시계열 예측 · 최적화 | 예정 |

### Track C. 보안 및 거버넌스

| No. | 예제 | 핵심 의사결정 | 분석 방법 | 상태 |
|---|---|---|---|---|
| **09** | [09-network_reachability](09-network_reachability/README.md) | 베스천 우회 및 비인가 접근 경로($R - P$) 탐색 | SPARQL · 그래프 도달성 · SHACL | 완료 |
| **10** | `10-agent_delegation_iam` | AI Agent 최소 권한 및 위임 범위 위반 검증 | 정책 추론 · SHACL | 예정 |
| **11** | `11-data_flow_privacy` | 개인정보의 저장·전송·외부 처리 경로 검증 | 데이터 계보 · 제약 검증 | 예정 |
| **12** | `12-multi_tenant_isolation` | 고객사 간 데이터·실행 환경 격리 위반 검증 | 교차 접근 경로 분석 | 예정 |

### Track D. 운영 안정성 및 품질

| No. | 예제 | 핵심 의사결정 | 분석 방법 | 상태 |
|---|---|---|---|---|
| **13** | `13-dependency_blast_radius` | 서비스 장애 발생 시 영향 범위 분석 | 그래프 탐색 · 장애 전파 | 예정 |
| **14** | `14-availability_reliability_cost` | 가용성 목표와 인프라 이중화 비용 결정 | 신뢰성 분석 · 몬테카를로 | 예정 |
| **15** | `15-transaction_consistency` | 분산 업무 처리 실패 및 중복 실행 방지 | 상태 전이 · 불변조건 검증 | 예정 |
| **16** | `16-agent_workflow_optimization` | 실행 이력 기반 비용·품질·속도 개선 | 그래프 분석 · 통계 · 최적화 | 예정 |

---

## 3. 공통 폴더 템플릿

```text
NN-example_name/
├── README.md              # 문제 정의, 온톨로지 구조, 실행 결과표·차트, PM 의사결정 요약
├── ontology/
│   ├── tbox.ttl           # 도메인 개념·관계 정의
│   ├── abox.ttl           # 시나리오 개체·가격·운영 데이터
│   └── shapes.ttl         # SHACL 정합성·정책 제약
├── queries/               # SPARQL 추출·탐색 질의 (*.rq)
├── scripts/               # SHACL 검증 + SPARQL 추출 + 정량 분석 실행 스크립트
├── tests/                 # pytest 회귀 테스트
└── outputs/               # 실행 산출물 (report.json)
```
