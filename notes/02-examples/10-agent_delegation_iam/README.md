# 10. AI Agent 위임 권한 및 최소 권한 검증 (`10-agent_delegation_iam`)

> **상위 목차:** [실전 의사결정 예제](../README.md) · **온톨로지 활용 비중:** 높음 (위임 체인 그래프 · SHACL 정책 검증 · SPARQL 범위 이탈 탐지)

---

## 1. 비즈니스 질문과 위임 체인 온톨로지

AI Agent가 고객 지원과 정산 업무를 자동 수행할 때, **현재 발급된 기술 자격증명(Credential)이 업무 위임 범위(Mandate)를 초과하거나 보안 정책(단기 수명·인간 승인 게이트)을 위반하고 있지 않은가?**

이 예제는 AI Agent의 권한 위임 체인(`Principal -> Mandate -> Actor (AIAgent) -> Credential -> Action -> Resource`)을 RDF/OWL([topology/tbox.ttl](topology/tbox.ttl))로 선언하고, **SHACL**([topology/shapes.ttl](topology/shapes.ttl))과 **SPARQL**([queries/01-find_delegation_violations.rq](queries/01-find_delegation_violations.rq))로 최소 권한(Least Privilege) 준수 여부를 기계적으로 검증한다.

### 의도적 위반 시나리오 (`topology/abox.ttl`)

| 위반 유형 | 대상 엔티티 | 위반 내용 | 탐지 수단 |
|---|---|---|---|
| **(a) 위임 범위 초과** | `SupportAgent` → `RefundDelete` | `SupportMandate` 허용 목록에 없는 `RefundDelete` 권한을 자격증명이 보유 | SPARQL (`01-find_delegation_violations.rq`) |
| **(b) 장기 정적 API 키** | `Cred_SupportStaticKey` | `WorkloadIdentity` 대신 `StaticAPIKey` 사용 및 `ttlHours = 720` (24시간 초과) | SHACL (`ShortLivedWorkloadIdentityShape`) |
| **(c) 고액 결제 승인 게이트 누락** | `HighValueRefund` | `amountLimitUsd = 5000` (`$1,000` 초과) 금융 액션에 인간 `ApprovalGate` 미연결 | SHACL (`HighImpactFinancialApprovalGateShape`) |

---

## 2. 조치 전(Misconfigured) AI Agent 위임 그래프

```mermaid
flowchart LR
    P1["OpsDirector (Principal)"] -->|"grants"| M1["SupportMandate<br>허용: TicketRead, OrderRead, SmallRefund"]
    M1 -->|"delegatedTo"| A1["SupportAgent (AIAgent)"]
    A1 -->|"usesCredential"| C1["Cred_SupportStaticKey<br>StaticAPIKey / TTL 720h [위반 b]"]
    C1 -->|"grants"| ACT1["TicketRead / OrderRead / SmallRefund"]
    C1 ==>|"grants [위반 a: Mandate 초과!]"| ACT2["RefundDelete (critical)"]
    ACT2 --> R1["BillingLedgerDB (restricted)"]

    P2["FinanceController (Principal)"] -->|"grants"| M2["FinanceMandate<br>허용: OrderRead, HighValueRefund"]
    M2 -->|"delegatedTo"| A2["FinanceAgent (AIAgent)"]
    A2 -->|"usesCredential"| C2["Cred_FinanceWorkloadID<br>WorkloadIdentity / TTL 1h"]
    C2 -->|"grants"| ACT3["HighValueRefund ($5,000)<br>ApprovalGate 누락 [위반 c]"]
    ACT3 --> R1

    style C1 fill:#ffe6e6,stroke:#cc0000,stroke-width:2px
    style ACT2 fill:#ffe6e6,stroke:#cc0000,stroke-width:2px
    style ACT3 fill:#fff0e6,stroke:#cc5500,stroke-width:2px
```

---

## 3. 검증 및 조치(Remediation) 결과 (`outputs/report.json`)

> 실행 명령: `python3 scripts/analyze.py` · 회귀 테스트: `pytest --import-mode=importlib tests/test_example.py` (**4 passed**)

| 검증 항목 | 조치 전 (`topology/abox.ttl`) | 조치 후 (`topology/abox_remediated.ttl`) |
|---|---:|---:|
| **SHACL 정책 검증 통과 여부** | **FAIL (위반 3건)** | **PASS (위반 0건)** |
| **SHACL — 정적 키 · TTL 초과** | 2건 (`Cred_SupportStaticKey`: `StaticAPIKey` 금지 + `720h > 24h`) | 0건 (`Cred_SupportWorkloadID`, `1h`) |
| **SHACL — 고액 액션 승인 게이트 누락** | 1건 (`HighValueRefund`, `$5,000`) | 0건 (`FinanceManagerGate` 연결) |
| **SPARQL — Mandate 범위 초과 액션** | 1건 (`SupportAgent` → `RefundDelete` on `BillingLedgerDB`) | 0건 (`RefundDelete` 회수) |
| **총 정책 위반 건수** | **4건** | **0건** |

### 조치 내역 (`topology/abox_remediated.ttl`)

1. **최소 권한 회수:** `SupportAgent`의 자격증명에서 `RefundDelete` 권한을 제거해 `SupportMandate`와 100% 일치시킨다.
2. **단기 Workload Identity 전환:** 720시간 수명의 `Cred_SupportStaticKey`를 폐기하고 1시간 수명(OIDC/SPIFFE)의 `Cred_SupportWorkloadID`로 교체한다.
3. **HITL 승인 게이트 결합:** `$5,000` 한도의 `HighValueRefund` 액션에 `FinanceManagerGate`(`approverRole: FinanceManager`)를 강제 연결한다.

---

## 4. 온톨로지 적용 vs 단순 CSV/Python 비교

| 관점 | 온톨로지 (RDF/OWL + SHACL + SPARQL) | 단순 CSV + Python 스크립트 |
|---|---|---|
| **유리한 상황** | 수십 개의 AI Agent, 다단계 위임 체인(`Principal -> Mandate -> Actor -> Credential -> Action -> Resource`), 조직별 승인 게이트 정책이 함께 진화할 때 | Agent가 1~2개뿐이고 권한 매핑 표가 고정된 소규모 프로토타입 |
| **장점** | `StaticAPIKey ⊑ Credential` 같은 클래스 계층과 다중 홉 관계(`Mandate` vs `Credential -> Action`)를 선언적 규칙(SHACL/SPARQL)으로 분리해 감사·CI 게이트에 즉시 재사용 가능 | 구현 코드가 짧고 초기 진입 장벽이 낮음 |
| **주의점** | TBox/Shapes 설계 초기에 도메인 용어 합의(Mandate vs Role 등)가 필요함 | 테이블 조인·예외 분기가 늘어날수록 권한 누수(예: 서브클래스 키 유형 누락)가 코드에 숨어들기 쉬움 |

---

## 5. 실행 및 테스트 방법

```bash
python3 scripts/analyze.py
pytest --import-mode=importlib tests/test_example.py -v
```
