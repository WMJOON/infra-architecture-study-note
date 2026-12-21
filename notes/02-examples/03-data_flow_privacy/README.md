# 03. 개인정보(PII) 데이터 계보 및 외부 LLM 전송 거버넌스 (`03-data_flow_privacy`)

> **상위 목차:** [실전 의사결정 예제](../README.md) · **온톨로지 활용 비중:** 높음 (데이터 계보 · 클래스 계층 추론 · SHACL/SPARQL 개인정보 보호 검증)

---

## 1. 비즈니스 질문과 프라이버시 거버넌스 온톨로지

AI Agent가 고객 문의·의료 상담 이력을 처리하면서 외부 LLM API와 제3자 분석 벤더로 데이터를 전송할 때, **마스킹되지 않은 개인정보(PII)가 외부 LLM으로 유출되거나 DPA(데이터 처리 계약) 없이 민감정보가 국외 이전되고 있지 않은가?**

이 예제는 `DataAsset`, `DataCategory`(`PII`/`Sensitive`/`Public`), `ProcessingActivity`, `Recipient`(`InternalRecipient`/`ExternalLLM`/`AnalyticsVendor`), `TransferRule`, `Safeguard`(`MaskingSafeguard`/`DPASafeguard`/`EncryptionSafeguard`)를 RDF/OWL([topology/tbox.ttl](topology/tbox.ttl))로 모델링하고, **RDFS 클래스 계층 추론(`ExternalLLM ⊑ ExternalRecipient`, `AnalyticsVendor ⊑ ExternalRecipient`)** 위에서 SHACL과 SPARQL로 위반 경로를 탐지한다.

### 의도적 위반 시나리오 (`topology/abox.ttl`)

| 위반 유형 | 처리 활동 (`ProcessingActivity`) | 대상 자산 (`DataCategory`) | 수신처 (`Recipient`) | 누락 보호조치 |
|---|---|---|---|---|
| **(a) 비마스킹 PII 외부 LLM 전송** | `Act_AgentPromptInference` | `CustomerPhone` (`PII`), `ResidentID` (`PII`) | `ExternalLLM_US` (US) | `MaskingSafeguard` 누락 |
| **(b) DPA 없는 민감정보 국외 이전** | `Act_ChurnAnalyticsExport` | `MedicalInquiryNote` (`Sensitive`) | `ExternalAnalytics_US` (US) | `DPASafeguard` 누락 |

---

## 2. 조치 전(Misconfigured) PII 데이터 계보 시각화

```mermaid
flowchart LR
    D1["CustomerPhone (PII)"] --> A3["Act_AgentPromptInference<br>적용: TLS13 (Masking 누락!)"]
    D2["ResidentID (PII)"] --> A3
    A3 ==>|"비마스킹 PII 유출 [위반 a]"| R2["ExternalLLM_US (US)<br>DPA: DPA_ExternalLLM"]

    D3["MedicalInquiryNote (Sensitive)"] --> A4["Act_ChurnAnalyticsExport<br>적용: TLS13 + PIIMaskingGateway"]
    A4 ==>|"DPA 미체결 국외 이전 [위반 b]"| R3["ExternalAnalytics_US (US)<br>DPA 없음!"]

    D4["ProductFAQ (Public)"] --> A1["Act_FAQInference (TLS13)"] -->|"정상"| R2
    D1 --> A2["Act_CRMUpdate (TLS13)"] -->|"내부 정상"| R1["InternalCRM (KR)"]

    style A3 fill:#ffe6e6,stroke:#cc0000,stroke-width:2px
    style R3 fill:#fff0e6,stroke:#cc5500,stroke-width:2px
```

---

## 3. SHACL · SPARQL 검증 결과 (`outputs/report.json`)

> 실행 명령: `python3 scripts/analyze.py` · 회귀 테스트: `pytest --import-mode=importlib tests/test_example.py` (**4 passed**)

| 검증 항목 | 조치 전 (`topology/abox.ttl`) | 조치 후 (`topology/abox_remediated.ttl`) |
|---|---:|---:|
| **SHACL 개인정보 정책 검증** | **FAIL (위반 3건)** | **PASS (위반 0건)** |
| **SPARQL — 비마스킹 PII 외부 전송** | 2건 (`CustomerPhone`, `ResidentID` → `ExternalLLM_US`) | 0건 (`PIIMaskingGateway` 적용) |
| **SPARQL — DPA 미체결 외부 이전** | 1건 (`MedicalInquiryNote` → `ExternalAnalytics_US`) | 0건 (`DPA_AnalyticsVendor` 체결) |
| **정상 흐름 오탐(False Positive)** | 0건 (`Public` FAQ · 내부 CRM 통과) | 0건 |

### 조치 내역 (`topology/abox_remediated.ttl`)

1. **PII 마스킹 게이트웨이 적용:** `Act_AgentPromptInference`에 `PIIMaskingGateway`(`MaskingSafeguard`)를 연결해 `CustomerPhone`·`ResidentID`가 외부 LLM에 전달되기 전 비식별 처리되도록 강제한다.
2. **DPA 계약 체결 반영:** `ExternalAnalytics_US`에 `DPA_AnalyticsVendor`(`DPASafeguard`)를 연결해 국외 이전 법적 근거를 충족한다.

---

## 4. 온톨로지 적용 vs 단순 CSV/Python 비교

| 관점 | 온톨로지 (RDF/OWL + SHACL + SPARQL) | 단순 CSV + Python 스크립트 |
|---|---|---|
| **유리한 상황** | 데이터 자산·수신처 유형(`ExternalLLM`, `AnalyticsVendor` 등)·관할권·보호조치 계층이 수시로 늘어나고 **법무·보안 감사 증적**이 필요할 때 | 외부 API가 1~2개뿐이고 단일 테이블로 체크리스트만 점검할 때 |
| **장점** | 새로운 외부 벤더 서브클래스를 추가해도 `rdfs:subClassOf* priv:ExternalRecipient` 추론 덕분에 기존 SHACL/SPARQL 규칙을 수정 없이 그대로 적용 가능 | 초기 스크립트 작성 속도가 빠름 |
| **주의점** | 데이터 분류 기준(`PII` vs `Sensitive`)과 `Safeguard` 택소노미를 사전에 정의해야 함 | 벤더 유형이나 보호조치 조건이 늘어날수록 `if/else` 분기 누락으로 인한 컴플라이언스 사각지대가 발생하기 쉬움 |

---

## 5. 실행 및 테스트 방법

```bash
python3 scripts/analyze.py
pytest --import-mode=importlib tests/test_example.py -v
```
