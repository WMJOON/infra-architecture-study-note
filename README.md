# 인프라 · 네트워크 · 시스템 아키텍처 학습 노트 (`infra-architecture-study-note`)

> **버전:** `v0.7.0` · **구성:** 개념 노트 3트랙 38편 완료(네트워크·보안 14 + 시스템 아키텍처 12 + 보안·개인정보·AI 거버넌스 12) · 실전 의사결정 예제 4트랙 16종 전체 완료(핵심 Track A·B / 심화 Track C·D) · 꼬리 질문 `04-questions/` · **공개 범위:** `Public` · **자매 노트:** [w3c-ontology-study-notes](https://github.com/WMJOON/w3c-ontology-study-notes) · [data-analysis-study-note](https://github.com/WMJOON/data-analysis-study-note)

이 저장소는 **네트워크, 보안, 시스템 아키텍처를 온톨로지(OWL/RDF · SHACL · SPARQL)로 모델링하여 트래픽과 사용량에 따른 운영 비용을 산출하고, 성능·보안·수익성 트레이드오프를 정량적으로 검증하기 위해** 만들어졌습니다.

---

## 1. 핵심 설계: 온톨로지 모델링 × 정량 의사결정 파이프라인

온톨로지가 **시스템 구조 · 가격 규칙 · 보안 제약**을 선언하면, SHACL로 데이터 정합성을 검증하고 SPARQL로 분석 대상을 추출해 Python · 통계 · 경영과학(LP · 대기행렬 · 몬테카를로)으로 최종 운영 비용과 의사결정 대안을 계산합니다.

```mermaid
flowchart LR
    A["네트워크 · 보안 · 아키텍처<br>형상 온톨로지 (RDF/OWL)"] --> B["SHACL 구조 · 정책 검증"]
    B --> C["SPARQL 관계 · 경로 추출<br>-> Graph / Matrix 변환"]
    D["운영 트래픽 · 가격 데이터<br>(CSV / YAML)"] --> E["NumPy · SciPy · Monte Carlo<br>(운영비용 · 용량 · 라우팅 · 위험)"]
    C --> E
    E --> F["PM 의사결정<br>(비용 · SLA · 보안 비교)"]
```

---

## 2. 실행 가능한 대표 의사결정 예제 16종 전체 (`notes/02-examples/`)

> **학습 우선순위 및 핵심 원칙:** 보안, 개인정보 보호, 권한 및 책임체계를 통해 **시스템이 운영될 수 있는 조건을 먼저 정의**하고(**Track A · 핵심**), 해당 제약조건을 충족하는 대안 중에서 **비용과 수익성을 최적화**한다(**Track B · 핵심**). **Track C**(성능·자원 배분)와 **Track D**(운영 안정성·품질)는 필요에 따라 참고하는 심화 학습 영역이다.

모든 예제는 **순수 형상**(`topology/` 또는 `ontology/`의 `tbox.ttl` · `abox.ttl` · `shapes.ttl`)과 **외부 운영·가격 데이터**(`data/*.csv`, `*.yaml`)를 분리하며, `queries/*.rq` · `scripts/analyze.py` · `tests/test_example.py`를 포함해 `pytest`로 재현 검증됩니다.

| 트랙 | 예제 | 핵심 의사결정 | 주요 산출 결과 |
|---|---|---|---|
| **Track A** (핵심 · 보안/거버넌스) | [01. Network Reachability](notes/02-examples/01-network_reachability/README.md) | 베스천 우회 및 비인가 접근 경로($R - P$) 탐지 | 시정 전 SHACL 위반 2건 · 2-hop 베스천 우회 탐지 → 시정 후 `R-P=0`, `O-P=0`, SHACL PASS |
| **Track A** (핵심 · 보안/거버넌스) | [02. Agent Delegation & IAM](notes/02-examples/02-agent_delegation_iam/README.md) | AI Agent 최소 권한 · 위임 범위(Mandate) 위반 검증 | 시정 전 SHACL 위반 3건 · 위임 범위 위반 1건 탐지 → 시정 후 위반 0건, SHACL PASS |
| **Track A** (핵심 · 보안/거버넌스) | [03. Data Flow & Privacy](notes/02-examples/03-data_flow_privacy/README.md) | PII 저장·전송·국외 처리 경로 및 DPA 계약 검증 | 시정 전 SHACL 위반 3건 · SPARQL PII/DPA 위반 3건 탐지 → 시정 후 위반 0건, SHACL PASS |
| **Track A** (핵심 · 보안/거버넌스) | [04. Multi-tenant Isolation](notes/02-examples/04-multi_tenant_isolation/README.md) | 고객사 간 데이터·캐시·실행 환경 격리 위반 검증 | 시정 전 SHACL 4건 · SPARQL 교차 테넌트/무파티션 캐시/전용 컴퓨팅·KMS 위반 4건 탐지 → 시정 후 0건 PASS |
| **Track B** (핵심 · 비용/수익성) | [05. Network Traffic Cost](notes/02-examples/05-network_traffic_cost/README.md) | 네트워크 형상(RDF) + 외부 CSV/행렬 연산($C = p^{\top} H^{\top} d + F$) 기반 트래픽 비용 비교 | Baseline `$7,315/월` (NAT 2대+이중과금) → Private Endpoint `$529/월` (**-92.8%**) → Self-hosted `$214/월` (**-97.1%**) |
| **Track B** (핵심 · 비용/수익성) | [06. AI Inference Unit Economics](notes/02-examples/06-ai_inference_unit_economics/README.md) | AI Agent 업무 유형별 건당 원가(ABC) 및 수익성 | Simple `$0.051` (+85.5%) · Order `$0.252` (+28.1%) · Complex `$1.110` (**-217% 적자**, 인간 에스컬레이션이 변동비 88%) |
| **Track B** (핵심 · 비용/수익성) | [07. GPU vs External API](notes/02-examples/07-gpu_vs_external_api/README.md) | 자체 GPU 서버 vs 외부 API 손익분기점 (05↔07 네트워크 통합 BEP 포함) | Compute 단독 1C BEP **5.36M req/월** → NAT 경유 API 포함 통합 BEP **4.27M req/월** (**-20.4% 단축**, 10M 기준 `+$10,020/월` 절감) |
| **Track B** (핵심 · 비용/수익성) | [08. FinOps & Cost Attribution](notes/02-examples/08-finops_cost_attribution/README.md) | 고객사·기능별 직접비/공통비 ABC 귀속 및 공헌이익 | 단순 균등 배분 시 흑자(`+$840`)로 보였던 `GrowthB`가 ABC 기준 **`-$2,160`(-24.0%) 적자**로 반전(숨은 Noisy Neighbor 탐지) |
| **Track C** (심화 · 성능/자원배분) | [09. Capacity Planning](notes/02-examples/09-capacity_planning/README.md) | 피크 트래픽 대응 GPU 수량 산정 ($M/M/c$ · 몬테카를로) | `c=8` P95 2.12s(FAIL) → **`c=12` 권장** (활용률 62.5%, P95 0.51s, `$26,400/월`) |
| **Track C** (심화 · 성능/자원배분) | [10. Model Routing Optimization](notes/02-examples/10-model_routing_optimization/README.md) | 비용·성공률·지연 제약 기반 모델 티어 배분(LP) | All-Large `$15,000/월` → Optimal LP **`$3,087/월` (-79.4%)**, SLA +1%p Shadow Price `+$733/월` |
| **Track C** (심화 · 성능/자원배분) | [11. Cache Strategy Optimization](notes/02-examples/11-cache_strategy_optimization/README.md) | Prompt/Semantic Cache 최적 TTL·유사도 및 PII 격리 | 최적 구성(`TTL 60m, sim 0.95`) 적중률 33.1%, **월 순절감 `+$1,671` (-31.5%)**, P95 `-20.6%` (PII 공유 캐시 SHACL 차단) |
| **Track C** (심화 · 성능/자원배분) | [12. Scaling & Resource Allocation](notes/02-examples/12-scaling_resource_allocation/README.md) | 24시간 수요 변동 대응 Reserved·On-Demand·Spot MILP 최적화 | Static Peak `$38,880/월` → **Hybrid MILP `$15,930/월` (-59.0%)** (100% On-Demand 대비 `-35.7%`, Realtime Spot 0대 보장) |
| **Track D** (심화 · 안정성/품질) | [13. Dependency & Blast Radius](notes/02-examples/13-dependency_blast_radius/README.md) | 서비스 장애 전파(Hard/Soft) 및 SPOF 시간당 매출 손실 분석 | 9개 서비스(6 Hard / 9 Soft) → Top SPOF `AuthService` (`$32,000/hr`), `OrderAPI` (`$18,000/hr`), `ExternalLLM` (`$12,000/hr`) |
| **Track D** (심화 · 안정성/품질) | [14. Availability & Reliability Cost](notes/02-examples/14-availability_reliability_cost/README.md) | 가용성 목표(99.95% SLA)와 이중화 총비용(TCO) 최적화 | SingleAZ `$700K/yr` → **MultiAZ Active-Active `$245K/yr` (최적, 99.976%)** → MultiRegion `$479K/yr` (99.996%, 수확체감) |
| **Track D** (심화 · 안정성/품질) | [15. Transaction Consistency](notes/02-examples/15-transaction_consistency/README.md) | 분산 Saga 보상·멱등성 키·Transactional Outbox 검증 | 시정 전 SHACL 위반 3건 · 월 9,657건 장애(`$261,736/월` 손실) → 시정 후 위반·정합성 손실 0건(`$3.14M/yr` 절감) |
| **Track D** (심화 · 안정성/품질) | [16. Agent Workflow Optimization](notes/02-examples/16-agent_workflow_optimization/README.md) | 실행 트레이스 기반 DAG 병렬화·모델 티어·재시도 최적화 | Baseline `$17,886/월`(P95 11.7s) → **Plan B `$4,564/월` (-74.5%)**, P95 **3.94s (-66.4%)**, 품질 94.7%(SLA PASS) |

---

## 3. 폴더 구조

```text
infra-architecture-study-note/
├── docs/
│   ├── 01-학습_로드맵.md               # 38편 개념 + 16종 예제 전체 커리큘럼 로드맵
│   └── dds/                            # DDS Turtle ABox + SHACL 검증 결과 (64/64 PASS)
└── notes/
    ├── 01-concepts/
    │   ├── 01-network_security/        # Track 1. 네트워크 · 보안 아키텍처 (14편 완료)
    │   ├── 02-system_architecture/     # Track 2. 시스템 아키텍처 · 분산 설계 (12편 완료)
    │   └── 03-security_governance/     # Track 3. 보안 · 개인정보 · AI 거버넌스 (12편 완료)
    ├── 02-examples/                    # 온톨로지 + 정량 의사결정 실행 예제 (4트랙 16종 전체 완료)
    └── 04-questions/                   # 꼬리 질문 · 실무 보안/아키텍처 점검 Q&A
```

---

## 4. 빠른 바로가기

| 영역 | 바로가기 | 요약 |
|---|---|---|
| **개념 노트** | [notes/01-concepts/README.md](notes/01-concepts/README.md) | Track 1(네트워크·보안 14편) + Track 2(시스템 아키텍처 12편) + Track 3(보안·개인정보·AI 거버넌스 12편) 전체 38편 |
| **거버넌스 이론** | [notes/01-concepts/03-security_governance/README.md](notes/01-concepts/03-security_governance/README.md) | AI PM · Product Designer용 12개 통제 영역(ISO 27001/42001 · NIST · OWASP · PIPA · GDPR · ISMS-P 추적성) |
| **실전 예제** | [notes/02-examples/README.md](notes/02-examples/README.md) | 형상 온톨로지(TTL·SHACL·SPARQL) × 외부 데이터/정량 분석(SciPy·MILP·Monte Carlo) 실행 예제 16종 전체 |
| **꼬리 질문** | [notes/04-questions/README.md](notes/04-questions/README.md) | 베스천 우회 경로 등 실무 의문점 Q&A |
| **학습 로드맵** | [docs/01-학습_로드맵.md](docs/01-학습_로드맵.md) | 38편 개념 + 16종 실전 예제 전체 학습 순서와 핵심 질문 |
| **구조화 검증** | [docs/dds/구조화_결과.md](docs/dds/구조화_결과.md) | 전 문서 DDS(RDF/Turtle) 변환 및 SHACL 검증 결과 (`64/64 PASS`) |

---

> **릴리스 이력:**
> - `v0.7.0` (2026-12-21) — **Track 3 보안 · 개인정보 · AI 거버넌스 12편 신설**: AI PM · Product Designer 관점의 12개 통제 영역(`01-보안과_거버넌스_기초` ~ `12-사고_대응과_업무_연속성`, 10개 공통 섹션 · 법률/표준/인증/프레임워크 구분 · Track A 거버넌스 예제 `01~04` 연계) 완간, 전 문서 GFM·링크 검증 및 DDS/SHACL `64/64 PASS`.
> - `v0.6.0` (2026-12-21) — **실전 예제 학습 순서 재구성(보안·거버넌스 우선)**: AI PM · Product Designer 관점에 맞춰 Track A(보안·거버넌스 `01~04`, 핵심) → Track B(인프라 비용·수익성 `05~08`, 핵심) → Track C(성능·자원 배분 `09~12`, 심화) → Track D(운영 안정성·품질 `13~16`, 심화)로 디렉터리·번호·상호 참조·DDS 재정렬(로직·온톨로지 변경 없음), `pytest` 54/54 · 링크 검증 · DDS/SHACL `51/51 PASS`.
> - `v0.5.0` (2026-12-21) — **4트랙 16개 실전 의사결정 예제 전체 완간**: 잔여 7종(`04-finops_cost_attribution`, `07-cache_strategy_optimization`, `08-scaling_resource_allocation`, `12-multi_tenant_isolation`, `14-availability_reliability_cost`, `15-transaction_consistency`, `16-agent_workflow_optimization`) 신설, 전체 16종 `pytest` 54/54 PASS 및 전 문서 DDS/SHACL `51/51 PASS`.
> - `v0.4.0` (2026-12-21) — 예제 `02·03·05·06` 형상(`topology/`)과 운영 데이터(`data/`) 분리 리팩토링 + `01↔03` 네트워크·추론 통합 BEP(NAT 경유 시 BEP `-20.4%` 단축) 연계 + 온톨로지 활용 비중 **높음** 예제 3종(`10-agent_delegation_iam`, `11-data_flow_privacy`, `13-dependency_blast_radius`) 신설, 전체 `pytest` 및 전 문서 DDS/SHACL `44/44 PASS`.
> - `v0.3.0` (2026-12-21) — `notes/02-examples/` 4트랙 16개 예제 마스터 체계 신설 및 **우선순위 1~6번 실행 예제 6종**(`01-network_traffic_cost`, `02-ai_inference_unit_economics`, `03-gpu_vs_external_api`, `05-capacity_planning`, `06-model_routing_optimization`, `09-network_reachability`) 완비(각 TTL·SHACL·SPARQL·Python/SciPy·pytest), 전 문서 DDS/SHACL `41/41 PASS`.
> - `v0.2.0` (2026-12-21) — Track 2 시스템 아키텍처·분산 설계 나머지 11편(`02-분산 시스템` ~ `12-경영과학과 자원 최적화`, 쿠버네티스·복원력·용량 계획 포함) 전면 완간으로 26편 전체 커리큘럼 완료, 전 문서 DDS/SHACL `34/34 PASS`.
> - `v0.1.0` (2026-12-21) — 저장소 신설: Track 1 네트워크·보안 아키텍처 14편(`01-IP 주소` ~ `14-Logging과 Observability`) + Track 2 시스템 아키텍처 설계(`01`) + 꼬리 질문(`01-베스천 우회 경로`) 및 26편 로드맵 공개.
