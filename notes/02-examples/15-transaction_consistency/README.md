# 15. 분산 트랜잭션 일관성 및 중복 실행 방지 (`15-transaction_consistency`)

> **상위 목차:** [실전 의사결정 예제](../README.md) · **온톨로지 활용 비중:** 중간 (Saga 단계·부작용·보상·멱등성·아웃박스 구조 선언 + SHACL 정적 검증 + 확률·몬테카를로 손실 정량화)

---

## 1. 비즈니스 질문과 관심사 분리

AI Agent가 고객의 환불 및 주문 취소 요청(월 100,000건)을 5단계 분산 Saga 워크플로우(`Step1_ValidatePolicy` → `Step2_CancelOrder` → `Step3_RefundPayment` → `Step4_RestoreInventory` → `Step5_SendNotification`)로 처리할 때, **멱등성 키·보상 트랜잭션·트랜잭셔널 아웃박스가 누락된 구조적 결함이 월간 몇 건의 정합성 사고와 얼마의 금전 손실(`$/mo`)을 유발하는가?**

이 예제는 **분산 워크플로우 구조·정책(Topology)** 과 **런타임 장애 확률·손실 단가(Data)** 를 분리합니다.
- **`topology/` (RDF/OWL + SHACL):** `SagaWorkflow`, `TransactionStep`, `SideEffectType`(`ReadOnly`, `Mutating`, `ExternalPayment`), `CompensationStep`, `IdempotencyGuard`, `OutboxPattern`의 순수 구조와 정책 플래그만 선언합니다. 장애율·재시도율·손실 단가는 TTL에 넣지 않습니다.
  - `abox.ttl` (개선 전): 3가지 구조적 일관성 결함을 포함한 오구성 토폴로지
  - `abox_remediated.ttl` (개선 후): 3가지 결함을 모두 보완한 목표 토폴로지
  - `shapes.ttl`: SHACL Core 규칙으로 배포 전 3가지 결함을 자동 차단
- **`data/failure_rates.yaml`:** 월간 트랜잭션 수(100,000건), 단계별 실패 확률·네트워크 재시도 확률·브로커 발행 실패 확률, 사고 유형별 단위 손실(중복 환불 `$45`, 고아 취소 주문 `$25`, 알림 누락 CS 비용 `$5`)을 별도 YAML로 관리합니다.
- **`scripts/analyze.py` (pySHACL + SPARQL + 확률/몬테카를로 시뮬레이터):** 두 토폴로지에 대해 SHACL 검증과 SPARQL 추출을 수행하고, 해석적 기대값(Deterministic)과 몬테카를로 시뮬레이션(`seed=42`, `N=100,000`)으로 개선 전·후 월간 사고 건수와 금전 손실을 정량 비교합니다.

---

## 2. AI Agent 환불·취소 Saga 토폴로지와 3대 구조적 결함

```mermaid
flowchart LR
    S1["Step1: ValidatePolicy<br>(ReadOnly)"]
    S2["Step2: CancelOrder<br>(Mutating)"]
    S3["Step3: RefundPayment<br>(ExternalPayment)"]
    S4["Step4: RestoreInventory<br>(Mutating)"]
    S5["Step5: SendNotification<br>(Mutating / Event)"]

    S1 --> S2 --> S3 --> S4 --> S5

    C2["Comp: RestoreOrderStatus<br>(Before: 누락 -> 결함 2)"]
    C3["Comp: VoidOrReverseRefund"]
    C4["Comp: ReReserveInventory"]
    C5["Comp: LogNotificationAudit"]

    G3["IdempotencyGuard<br>(Before: 누락 -> 결함 1)"]
    O5["TransactionalOutbox<br>(Before: 누락 -> 결함 3)"]

    S2 -.->|"compensatedBy"| C2
    S3 -.->|"compensatedBy"| C3
    S4 -.->|"compensatedBy"| C4
    S5 -.->|"compensatedBy"| C5

    G3 -.->|"protectedByGuard"| S3
    O5 -.->|"usesOutbox"| S5

    style S2 fill:#ffe6e6,stroke:#cc0000,stroke-width:2px
    style S3 fill:#ffe6e6,stroke:#cc0000,stroke-width:2px
    style S5 fill:#ffe6e6,stroke:#cc0000,stroke-width:2px
    style C2 fill:#fff7e6,stroke:#cc7700,stroke-dasharray: 5 5
    style G3 fill:#fff7e6,stroke:#cc7700,stroke-dasharray: 5 5
    style O5 fill:#fff7e6,stroke:#cc7700,stroke-dasharray: 5 5
```

### SHACL 정적 검증으로 탐지된 3가지 구조적 결함 (`abox.ttl`)

| 결함 대상 단계 | 위반 SHACL Shape | 구조적 원인 (Before) | 런타임 사고 유형 | 단위 손실 | 개선 조치 (`abox_remediated.ttl`) |
|---|---|---|---|---:|---|
| **`Step3_RefundPayment`** | `ExternalPaymentIdempotencyShape` | `ExternalPayment` 단계에 `hasIdempotencyKey=false` | 타임아웃 후 네트워크 재시도 시 **중복 환불** | `$45` | `PaymentIdempotencyKeyGuard` 적용 (`hasIdempotencyKey=true`) |
| **`Step2_CancelOrder`** | `MutatingStepCompensationShape` | `Mutating` 단계에 `compensatedBy` 미선언 | `Step3`·`Step4` 실패 시 주문이 취소 상태로 고착(**고아 주문**) | `$25` | `Comp_RestoreOrderStatus` 보상 트랜잭션 연결 |
| **`Step5_SendNotification`** | `EventPublishingOutboxShape` | `publishesEvent=true`이나 `usesTransactionalOutbox=false` | DB 커밋 후 브로커 발행 실패(**Dual-Write 알림 누락**) | `$5` | `NotificationOutboxTable` 적용 (`usesTransactionalOutbox=true`) |

---

## 3. 개선 전·후 일관성 사고 및 월간 손실 분석 (`outputs/report.json`)

> 실행 명령: `python3 scripts/analyze.py` · 회귀 테스트: `pytest --import-mode=importlib tests/test_example.py` (**4 passed**) · SHACL: Before **FAIL (3 violations)** → After **PASS (0 violations)**

월간 100,000건 기준, 해석적 기대값(Deterministic)과 몬테카를로 시뮬레이션(`seed=42`, 100,000회) 결과는 오차 1.2% 이내로 일치합니다.

| 사고 유형 | 단위 손실 | Before 기대 건수 (Det) | Before 시뮬레이션 건수 (MC) | **Before 월간 손실 (Det)** | Before 월간 손실 (MC) | After 월간 손실 |
|---|---:|---:|---:|---:|---:|---:|
| **중복 환불 (`Step3`)** | `$45` | 3,385.55건 | 3,412건 | **`$152,349.75`** | `$153,540.00` | `$0.00` |
| **고아 취소 주문 (`Step2`)** | `$25` | 3,901.42건 | 3,857건 | **`$97,535.50`** | `$96,425.00` | `$0.00` |
| **알림 누락 CS (`Step5`)** | `$5` | 2,370.06건 | 2,348건 | **`$11,850.30`** | `$11,740.00` | `$0.00` |
| **합계 (월간)** | — | **9,657.03건** | **9,617건** | **`$261,735.55`** | **`$261,705.00`** | **`$0.00`** |

```mermaid
xychart-beta
    title "개선 전(Before) 사고 유형별 월간 금전 손실 (USD/mo, Deterministic)"
    x-axis ["Duplicate Refund ($45)", "Orphan Order ($25)", "Missed Notification ($5)", "After Remediation"]
    y-axis "월간 손실 (USD/mo)" 0 --> 170000
    bar [152350, 97536, 11850, 0]
```

### PM · 아키텍처 핵심 인사이트

1. **연간 약 `$3.14M` 손실 방어:** 3가지 구조적 패턴(멱등성 키·보상 트랜잭션·아웃박스)을 누락한 채 월 100,000건 규모의 AI Agent 환불 워크플로우를 운영하면 월 **`$261,735.55`**(연 **`$3,140,826.60`**)의 정합성 손실이 발생합니다.
2. **투자 우선순위는 명확한 1·2·3순위:** 전체 손실의 **58.2%**(`$152,349.75/mo`)가 `Step3_RefundPayment`의 중복 환불에서, **37.3%**(`$97,535.50/mo`)가 `Step2_CancelOrder`의 보상 누락에서 발생합니다. 알림 누락(`$11,850.30/mo`, 4.5%)보다 결제 멱등성과 주문 보상 구현을 최우선 스프린트에 배치해야 합니다.
3. **CI 게이트로의 전이:** 확률 계산 이전에 SHACL 검증만으로 배포 전 3건의 구조적 결함을 100% 사전 차단할 수 있습니다.

---

## 4. 온톨로지 적용 vs 단순 CSV/Python 비교

이 예제의 온톨로지 활용 비중은 **중간** 입니다.

| 관점 | 온톨로지 (RDF/OWL + SHACL) + 시뮬레이터 | 단순 CSV + Python 스크립트 |
|---|---|---|
| **유리한 상황** | 여러 도메인(환불·정산·발주)의 AI Agent Saga가 수십 개 이상 늘어나고, "모든 `ExternalPayment`는 멱등성 필수", "모든 `Mutating`은 보상 필수" 같은 **전사 정합성 불변식(Invariant)** 을 CI에서 공통 검증할 때 | 단일 Saga(5단계 이하)의 장애 손실만 1회성으로 추산해 리포트를 작성할 때 |
| **장점** | 단계의 부작용 유형(`SideEffectType`)과 가드·보상·아웃박스 연결을 선언적 그래프로 표현하므로, 새로운 워크플로우를 추가해도 동일 `shapes.ttl`로 결함을 자동 검출하고 `failure_rates.yaml`만 갱신해 손실을 재계산 가능 | YAML/CSV 테이블과 Python `if` 조건문 몇 줄로 빠르게 시뮬레이터를 구현 가능 |
| **주의점 (중간 비중인 이유)** | 정합성 규칙의 **구조적 검증** 은 SHACL이 뛰어나지만, 실제 장애 전파 확률·몬테카를로 시뮬레이션과 금전 손실 추산은 Python/NumPy 연산이 담당해야 하므로 온톨로지를 구조 계약 계층으로 한정하는 것이 합리적 | 워크플로우가 늘어날수록 "어떤 단계가 외부 결제인지", "보상이 누락됐는지" 검사하는 규칙이 코드 곳곳에 중복되어 정책 누락 위험이 커짐 |

---

## 5. 실행 및 테스트 방법

```bash
python3 scripts/analyze.py
pytest --import-mode=importlib tests/test_example.py -v
```
