# 04. 멀티테넌트 격리 위반 검증 (`04-multi_tenant_isolation`)

> **상위 목차:** [실전 의사결정 예제](../README.md) · **온톨로지 활용 비중:** 높음 (테넌트-아이덴티티-리소스 격리 그래프 · SHACL 컴플라이언스 검증 · SPARQL 교차 접근 탐지)

---

## 1. 비즈니스 질문과 멀티테넌트 격리 온톨로지

B2B SaaS AI Agent 플랫폼이 금융(`TenantA_FinCorp`), 헬스케어(`TenantB_HealthCo`), 리테일(`TenantC_Retail`) 고객사를 동시에 수용할 때, **현재 배포된 IAM 권한·공유 캐시·실행 파드 구성이 고객사 간 데이터 유출(Cross-Tenant Leak)이나 규제 고객사의 전용(Dedicated) 컴플라이언스 계약을 위반하고 있지 않은가?**

이 예제는 테넌트, 실행 아이덴티티, 리소스(`VectorIndex`, `ObjectBucket`, `CacheNamespace`, `ExecutionPod`), 접근 권한(`AccessGrant`)의 구조와 정책을 RDF/OWL([topology/tbox.ttl](topology/tbox.ttl))로 선언하고, **SHACL**([topology/shapes.ttl](topology/shapes.ttl))과 **SPARQL**([queries/01-find_isolation_violations.rq](queries/01-find_isolation_violations.rq))로 격리 위반을 기계적으로 검증한다.

### 의도적 격리 위반 시나리오 (`topology/abox.ttl`)

| 위반 카테고리 | 대상 엔티티 | 위반 내용 | 탐지 수단 |
|---|---|---|---|
| **(1) 교차 테넌트 직접 접근** | `TenantA_Agent` → `TenantB_VectorIndex` | `TenantA_FinCorp` 소속 에이전트가 `TenantB_HealthCo` 소유의 전용 벡터 인덱스에 읽기 권한(`Grant_A_CrossTenantLeak`)을 보유 | SHACL (`CrossTenantAccessShape`) + SPARQL |
| **(2) 파티션 미적용 공유 캐시** | `SharedSemanticCache` | `Pooled` 시맨틱 캐시를 복수 테넌트가 공유하면서 `hasTenantKeyPartition = false`로 테넌트 네임스페이스 키 분리가 누락됨 | SHACL (`PooledCachePartitionShape`) + SPARQL |
| **(3-a) 규제 테넌트 전용 컴퓨트 위반** | `TenantB_Agent` → `SharedExecutionPod` | `requiresDedicatedCompute = true`인 규제 고객사(`TenantB_HealthCo`)가 `Pooled` 공용 실행 파드에 스케줄링됨 | SHACL (`DedicatedComputeComplianceShape`) + SPARQL |
| **(3-b) 규제 테넌트 전용 KMS 누락** | `TenantB_VectorIndex` | `requiresDedicatedKMS = true`인 규제 고객사(`TenantB_HealthCo`)의 전용 벡터 인덱스에 `encryptedWithTenantKMS = false` | SHACL (`DedicatedKMSComplianceShape`) + SPARQL |

---

## 2. 조치 전(Misconfigured) 멀티테넌트 격리 토폴로지

```mermaid
flowchart LR
    subgraph TA["TenantA_FinCorp (regulated-finance)"]
        IDA["TenantA_Agent"]
        VA["TenantA_VectorIndex<br>(Dedicated / KMS OK)"]
        PA["TenantA_ExecutionPod<br>(Dedicated)"]
    end

    subgraph TB["TenantB_HealthCo (regulated-hipaa)"]
        IDB["TenantB_Agent"]
        VB["TenantB_VectorIndex<br>(Dedicated / KMS 누락 [위반 3-b])"]
    end

    subgraph TC["TenantC_Retail (standard)"]
        IDC["TenantC_Agent"]
        VC["TenantC_VectorIndex<br>(Dedicated)"]
    end

    subgraph SHARED["Pooled Shared Resources"]
        CACHE["SharedSemanticCache<br>(Pooled / Partition=false [위반 2])"]
        SPOD["SharedExecutionPod<br>(Pooled)"]
    end

    IDA --> VA
    IDA --> PA
    IDA --> CACHE
    IDA ==>|"Grant_A_CrossTenantLeak [위반 1]"| VB

    IDB --> VB
    IDB --> CACHE
    IDB ==>|"Pooled Compute [위반 3-a]"| SPOD

    IDC --> VC
    IDC --> CACHE
    IDC --> SPOD

    style VB fill:#ffe6e6,stroke:#cc0000,stroke-width:2px
    style CACHE fill:#fff0e6,stroke:#cc5500,stroke-width:2px
    style SPOD fill:#ffe6e6,stroke:#cc0000,stroke-width:2px
```

---

## 3. 검증 및 조치(Remediation) 결과 (`outputs/report.json`)

> 실행 명령: `python3 scripts/analyze.py` · 회귀 테스트: `pytest --import-mode=importlib tests/test_example.py` (**4 passed**)

| 검증 항목 | 조치 전 (`topology/abox.ttl`) | 조치 후 (`topology/abox_remediated.ttl`) |
|---|---:|---:|
| **SHACL 정책 검증 통과 여부** | **FAIL (위반 4건)** | **PASS (위반 0건)** |
| **SPARQL 격리 위반 탐지 건수** | **4건** | **0건** |
| **교차 테넌트 직접 접근 (`cross_tenant_direct_access`)** | 1건 (`TenantA_Agent` → `TenantB_VectorIndex`) | 0건 (권한 회수) |
| **파티션 미적용 공유 캐시 (`unpartitioned_shared_cache`)** | 1건 (`SharedSemanticCache`) | 0건 (`hasTenantKeyPartition = true`) |
| **전용 컴퓨트 위반 (`dedicated_compute_violation`)** | 1건 (`TenantB_Agent` → `SharedExecutionPod`) | 0건 (`TenantB_ExecutionPod` 전용 분리) |
| **전용 KMS 누락 (`dedicated_kms_violation`)** | 1건 (`TenantB_VectorIndex`) | 0건 (`encryptedWithTenantKMS = true`) |

### 조치 내역 (`topology/abox_remediated.ttl`)

1. **교차 테넌트 권한 회수:** `TenantA_Agent`가 `TenantB_VectorIndex`에 접근할 수 있던 `Grant_A_CrossTenantLeak`를 제거해 물리·논리 소유권 경계를 복구한다.
2. **공유 캐시 키 파티셔닝 강제:** `SharedSemanticCache`에 `hasTenantKeyPartition = true`를 적용해 모든 캐시 조회/저장에 테넌트 네임스페이스 프리픽스를 강제한다.
3. **규제 고객사 전용 컴퓨트 및 KMS 적용:** `TenantB_HealthCo` 전용 `TenantB_ExecutionPod`를 프로비저닝해 `SharedExecutionPod`에서 분리하고, `TenantB_VectorIndex`에 고객사 전용 KMS 암호화(`encryptedWithTenantKMS = true`)를 활성화한다.

---

## 4. 온톨로지 적용 vs 단순 CSV/Python 비교

이 예제의 온톨로지 활용 비중은 **높음**이다. 멀티테넌트 격리는 수치 최적화가 아니라 **테넌트 컴플라이언스 등급, 아이덴티티 소속, 리소스 계층(`VectorIndex`, `CacheNamespace`, `ExecutionPod`), 접근 경로(`AccessGrant` / `canAccess`) 간의 관계 제약**을 검증하는 문제이기 때문이다.

| 관점 | 온톨로지 (RDF/OWL + SHACL + SPARQL) | 단순 CSV + Python 스크립트 |
|---|---|---|
| **유리한 상황** | 규제 고객사(금융·의료)와 일반 고객사가 혼재하고, 벡터 DB·시맨틱 캐시·실행 파드·오브젝트 스토리지 등 리소스 유형이 계속 늘어날 때 | 테넌트 2~3개와 단일 DB 스키마만 정적으로 점검하는 초기 프로토타입 |
| **장점** | `AgentIdentity ⊑ Identity`, `VectorIndex ⊑ Resource` 같은 클래스 계층과 다중 홉 관계(`Identity -> Tenant` vs `Resource -> Tenant`)를 선언적 규칙으로 분리해, 새 리소스나 권한이 추가돼도 CI 단계에서 즉시 위반을 차단 가능 | 초기 구현 속도가 빠르고 별도 RDF 라이브러리 학습이 불필요 |
| **주의점** | 실제 클라우드 IAM·Kubernetes NetworkPolicy·Redis 설정을 `abox.ttl`로 주기적 수집(Export)하는 파이프라인이 필요함 | 리소스 유형과 규제 등급 조합이 늘어날수록 조건 분기가 코드 곳곳에 흩어져 예외 누락(예: 신규 공유 캐시 파티션 누락)이 발생하기 쉬움 |

---

## 5. 실행 및 테스트 방법

```bash
python3 scripts/analyze.py
pytest --import-mode=importlib tests/test_example.py -v
```
