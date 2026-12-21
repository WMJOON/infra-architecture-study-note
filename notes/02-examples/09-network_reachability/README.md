# 예제 09: AI Agent VPC 네트워크 도달성 및 베스천 우회 탐지 (`09-network_reachability`)

> **상위 목차:** [실전 의사결정 예제 목차](../README.md)

**AI Agent 프로덕션 VPC의 실제 방화벽 규칙($R$), 승인된 보안 정책($P$), VPC Flow Log 관측 트래픽($O$)을 온톨로지로 통합 모델링하고, SHACL · SPARQL · 다중 홉 그래프 탐색(DFS)으로 비인가 접근 경로($R - P$), 정책 누락($P - R$), 관측 위반($O - P$) 및 베스천(Bastion) 우회 경로를 자동 탐지·검증하는 보안 거버넌스 예제**입니다.

---

## 1. VPC 토폴로지 및 3개 집합 정의

### 노드 및 서브넷 구성 (8개 노드, 5개 서브넷)

| 서브넷 (Tier) | 소속 노드 | 보안 역할 |
|---|---|---|
| `ExternalZone` (external) | `Internet` | 외부 공용 네트워크 |
| `PublicSubnet` (public) | `LoadBalancer`, `Bastion` | 승인된 유일한 외부 진입점 (HTTPS 443 / SSH 22) |
| `AppSubnet` (app) | `AppAPI`, `AgentOrchestrator`, `LegacyAdminServer` | 내부 애플리케이션 및 레거시 관리 서버 |
| `InferenceSubnet` (inference) | `LLMServer` | AI Agent 내부 GPU 추론 서버 |
| `DataSubnet` (data) | `ProdDB` | 고객·거래 핵심 데이터베이스 (외부 직접 인입 절대 금지) |

### 보안 거버넌스 3대 차집합

- **$R - P$ (비인가 허용 규칙)**: 보안 정책에 없지만 방화벽에 열려 있는 규칙 → 즉시 차단 대상
- **$P - R$ (정책 대비 미반영/차단 규칙)**: 승인된 정책이지만 방화벽에 누락된 규칙 → 운영 장애 원인
- **$O - P$ (관측된 정책 위반 트래픽)**: 실제 VPC Flow Log에서 탐지된 비인가 트래픽 → 긴급 보안 사고 조사 대상

---

## 2. 조치 전(Misconfigured) VPC 도달성 및 우회 경로 시각화

조치 전 그래프([ontology/abox.ttl](ontology/abox.ttl))에는 외부 벤더 임시 SSH(`Internet -> LegacyAdminServer:22`)와 마이그레이션 후 미삭제된 DB 규칙(`LegacyAdminServer -> ProdDB:5432`)이 남아 있어, **Bastion을 완전히 우회해 `ProdDB`에 도달하는 2홉 공격 경로**가 형성되어 있습니다.

```mermaid
flowchart LR
    EXT["Internet (ExternalZone)"]
    LB["LoadBalancer (PublicSubnet)"]
    BAS["Bastion (PublicSubnet)"]
    API["AppAPI (AppSubnet)"]
    ORCH["AgentOrchestrator (AppSubnet)"]
    LEG["LegacyAdminServer (AppSubnet)"]
    LLM["LLMServer (InferenceSubnet)"]
    DB["ProdDB (DataSubnet)"]

    EXT -->|":443 (승인)"| LB
    EXT -->|":22 (승인)"| BAS
    LB -->|":8080 (승인)"| API
    API -->|":8081 (승인)"| ORCH
    ORCH -->|":8000 (승인)"| LLM
    ORCH -->|":5432 (승인)"| DB
    BAS -->|":22 (승인)"| API
    BAS -->|":22 (승인)"| LEG
    BAS -->|":5432 (승인)"| DB
    BAS -.->|":22 (P-R 누락)"| LLM

    EXT ==>|":22 [R-P / O-P 우회!]"| LEG
    LEG ==>|":5432 [R-P / O-P 우회!]"| DB

    style LEG fill:#ffe6e6,stroke:#cc0000,stroke-width:2px
    style DB fill:#fff0e6,stroke:#cc5500,stroke-width:2px
```

---

## 3. SHACL · SPARQL · 다중 홉 탐색 결과

[scripts/analyze.py](scripts/analyze.py)는 조치 전([ontology/abox.ttl](ontology/abox.ttl))과 조치 후([ontology/abox_remediated.ttl](ontology/abox_remediated.ttl))를 모두 검증하여 [outputs/report.json](outputs/report.json)에 기록합니다.

### 조치 전 vs 조치 후 종합 비교

| 검증 항목 | 조치 전 (`abox.ttl`) | 조치 후 (`abox_remediated.ttl`) |
|---|---:|---:|
| **SHACL 정책 검증 통과 여부** | **FAIL (위반 2건)** | **PASS (위반 0건)** |
| **$R - P$ (비인가 방화벽 규칙)** | 2건 | 0건 |
| **$P - R$ (승인 정책 미반영)** | 1건 | 0건 |
| **$O - P$ (관측된 정책 위반 트래픽)** | 2건 (일 180건 연결) | 0건 |
| **`Internet -> ProdDB` 도달 가능 경로 수** | 5개 (비인가 2개 포함) | 3개 (승인 경로와 100% 일치) |

### 탐지된 $R - P$, $P - R$, $O - P$ 상세 내역 (조치 전)

| 집합 | 규칙/로그 ID | 출발지 | 목적지 | 포트 | 비고 / 관측량 |
|---|---|---|---|---:|---|
| **$R - P$** | `FW_MISCONFIG_Internet_LegacyAdmin` | `Internet` | `LegacyAdminServer` | 22 | Bastion 우회 외부 SSH 개방 |
| **$R - P$** | `FW_MISCONFIG_LegacyAdmin_ProdDB` | `LegacyAdminServer` | `ProdDB` | 5432 | 레거시 서버의 DB 직접 접근 허용 |
| **$P - R$** | `Pol_Bastion_LLM` | `Bastion` | `LLMServer` | 22 | MLOps 점검용 SSH 규칙 누락 |
| **$O - P$** | `Obs_VIOLATION_Internet_LegacyAdmin` | `Internet` | `LegacyAdminServer` | 22 | **일 142건** 비인가 SSH 연결 관측 |
| **$O - P$** | `Obs_VIOLATION_LegacyAdmin_ProdDB` | `LegacyAdminServer` | `ProdDB` | 5432 | **일 38건** 비인가 DB 쿼리 관측 |

### 다중 홉(DFS) 비인가 `Internet -> ProdDB` 경로 및 SHACL 위반 내역

1. **비인가 다중 홉 경로 (2건 탐지)**:
   - **직접 Bastion 우회 (2홉)**: `Internet --(:22)--> LegacyAdminServer --(:5432)--> ProdDB` (`bypasses_bastion = true`)
   - **비인가 측면 이동 (3홉)**: `Internet --(:22)--> Bastion --(:22)--> LegacyAdminServer --(:5432)--> ProdDB`
2. **SHACL 위반 (2건 탐지, [ontology/shapes.ttl](ontology/shapes.ttl))**:
   - `NoDirectPublicSSHExceptBastionShape`: `FW_MISCONFIG_Internet_LegacyAdmin` (외부 구역에서 Bastion 이외 노드로 포트 22 개방 금지 위반)
   - `DataSubnetNoUnapprovedTwoHopBypassShape`: `ProdDB` (비승인 중간 노드를 통한 외부→DataSubnet 2홉 우회 금지 위반)
   - 추가로 `DataSubnetNoDirectPublicIngressShape`는 `ExternalZone -> DataSubnet` 직접 인입 규칙이 추가될 경우 즉시 위반을 차단하며, 단위 테스트([tests/test_example.py](tests/test_example.py))로 검증합니다.

---

## 4. 조치(Remediation) 내역 및 PM · 보안 거버넌스 요약

1. **즉시 차단 ($R - P$, $O - P$ 해소)**: `FW_MISCONFIG_Internet_LegacyAdmin` (포트 22) 및 `FW_MISCONFIG_LegacyAdmin_ProdDB` (포트 5432) 방화벽 규칙을 삭제하고, 기존 외부 접속 이력(일 142건/38건)에 대한 침해 사고 조사를 수행합니다.
2. **누락 정책 반영 ($P - R$ 해소)**: 승인된 MLOps 유지보수 경로인 `FW_Bastion_LLM` (`Bastion -> LLMServer:22`) 규칙을 반영합니다.
3. **CI/CD 게이트 통합**: 인프라 변경(Terraform/Security Group PR) 시 `abox.ttl`을 갱신하고 `pyshacl` + SPARQL 검사를 자동 실행하면, **SHACL 위반 0건 · $R - P = 0$ · 우회 경로 0건**을 배포 전 단계에서 기계적으로 보증할 수 있습니다.

---

## 5. 실행 및 테스트 방법

```bash
python3 scripts/analyze.py
pytest tests/test_example.py -v
```
