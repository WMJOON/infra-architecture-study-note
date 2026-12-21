# Track 3. 보안 · 개인정보 · AI 거버넌스 (`03-security_governance/`)

> **상위 목차:** [개념 노트 전체 목차](../README.md) · [학습 로드맵](../../../docs/01-학습_로드맵.md) · [실전 예제 Track A](../../02-examples/README.md#track-a-보안-및-거버넌스-0104--핵심-학습-영역)

**AI Product Manager와 Product Designer**가 제품 요구사항(PRD)을 정의할 때 "무엇을 준수해야 하며, 왜 그렇게 설계해야 하는가"의 이론적·제도적 근거를 정리한 **12개 통제 영역**(Control Domain) 학습 노트입니다. 보안 기술 구현 자체보다 **제품이 운영되기 위해 충족해야 할 조건을 정의하고 검증·증빙하는 체계**에 집중하며, CPPG·AIGP 핵심 주제도 자연스럽게 포괄합니다.

---

## 1. 추적성 원칙 (Traceability Chain)

PRD에 보안·개인정보 요구사항을 비기능적 요구사항(NFR) 목록으로만 나열하는 대신, 아래 추적성 고리를 따라 **각 요구사항의 존재 근거와 증빙 기준**을 명시합니다.

```mermaid
flowchart LR
    A["법률 · 국제 표준 · 인증<br>(PIPA · GDPR · ISO 42001 · NIST)"] --> B["위험 식별 · 평가<br>(Risk Assessment)"]
    B --> C["통제 영역 · 항목<br>(Control Domain)"]
    C --> D["제품 설계 요구사항<br>(PRD · UX · Policy)"]
    D --> E["기술 · 관리적 구현<br>(Architecture · Process)"]
    E --> F["검증 · 테스트<br>(SHACL · SPARQL · Audit)"]
    F --> G["증빙 자료<br>(Evidence · Artifact)"]
```

> **구분 원칙:** 법률(법적 강제), 인증·보증 제도(제3자 평가), 국제 표준(합의된 관리·통제 기준), 권고 프레임워크(자율 가이드)는 성격이 다르며, 실제 적용 범위는 **사업 영역 · 서비스 제공 지역 · 처리 데이터 · 계약 조건**에 따라 달라집니다. 각 노트의 표준 매핑은 제품 기획 및 학습 목적의 참고 분류이며, 개별 조항의 법률 자문이나 인증 심사 대조표가 아닙니다.

---

## 2. 통제 영역별 12편 목차

| 번호 | 노트 | 통제 영역 (영문) | 핵심 질문 |
|---|---|---|---|
| 1 | [01. 보안과 거버넌스 기초](01-보안과_거버넌스_기초.md) | Security & Governance Fundamentals | 법률, 표준, 인증, 정책은 어떻게 다른가? |
| 2 | [02. 위험 관리](02-위험_관리.md) | Risk Management | 위험을 어떻게 식별하고 평가하는가? |
| 3 | [03. 식별과 접근 관리](03-식별과_접근_관리.md) | Identity & Access Management | 누가 어떤 자원에 접근할 수 있는가? |
| 4 | [04. 네트워크 보안 거버넌스](04-네트워크_보안_거버넌스.md) | Network Security | 어떤 통신 경로를 허용해야 하는가? |
| 5 | [05. 데이터 분류와 보호](05-데이터_분류와_보호.md) | Data Classification & Protection | 어떤 데이터를 어떻게 보호해야 하는가? |
| 6 | [06. Privacy by Design](06-Privacy_by_Design.md) | Privacy by Design | 개인정보 보호를 제품 설계에 어떻게 반영하는가? |
| 7 | [07. 애플리케이션과 API 보안](07-애플리케이션과_API_보안.md) | Application & API Security | 애플리케이션과 API의 보안 요건은 무엇인가? |
| 8 | [08. 클라우드와 테넌트 보안](08-클라우드와_테넌트_보안.md) | Cloud & Tenant Security | 클라우드 환경에서 책임과 격리를 어떻게 정의하는가? |
| 9 | [09. AI와 Agent 보안 거버넌스](09-AI와_Agent_보안_거버넌스.md) | AI & Agent Security | AI의 판단과 실행을 어디까지 허용할 것인가? |
| 10 | [10. 감사와 책임성](10-감사와_책임성.md) | Audit & Accountability | 누가 무엇을 수행했는지 어떻게 증명하는가? |
| 11 | [11. 제3자와 공급망 위험](11-제3자와_공급망_위험.md) | Third-party & Supply Chain Risk | 외부 모델과 API 제공자의 위험을 어떻게 관리하는가? |
| 12 | [12. 사고 대응과 업무 연속성](12-사고_대응과_업무_연속성.md) | Incident Response & Continuity | 사고 발생 시 어떻게 대응하고 복구하는가? |

---

## 3. 실전 예제(Track A)와의 연결

새로운 예제를 추가하지 않고 기존 **Track A(보안 및 거버넌스)** 실행 예제 4종에 준수 기준과 통제 항목을 직접 연결했습니다.

| 실전 예제 (Track A) | 연결된 주요 준수 기준 | 핵심 통제 | 관련 Track 3 노트 |
|---|---|---|---|
| [01. Network Reachability](../../02-examples/01-network_reachability/README.md) | ISO/IEC 27002, NIST SP 800-207, ISMS-P | 네트워크 분리, 접근 통제, 우회 경로 탐지 | [04. 네트워크 보안 거버넌스](04-네트워크_보안_거버넌스.md) |
| [02. Agent Delegation & IAM](../../02-examples/02-agent_delegation_iam/README.md) | ISO/IEC 27002, ISO/IEC 42001, OWASP LLM/Agentic AI | 최소 권한, 위임(Mandate), 승인, 책임 추적 | [03. 식별과 접근 관리](03-식별과_접근_관리.md), [09. AI와 Agent 보안 거버넌스](09-AI와_Agent_보안_거버넌스.md) |
| [03. Data Flow & Privacy](../../02-examples/03-data_flow_privacy/README.md) | GDPR, 개인정보 보호법(PIPA), ISO/IEC 27701 | 처리 목적, 최소 수집, 마스킹, 국외 이전·DPA, 파기 | [05. 데이터 분류와 보호](05-데이터_분류와_보호.md), [06. Privacy by Design](06-Privacy_by_Design.md), [11. 제3자와 공급망 위험](11-제3자와_공급망_위험.md) |
| [04. Multi-tenant Isolation](../../02-examples/04-multi_tenant_isolation/README.md) | ISO/IEC 27002, OWASP ASVS, ISMS-P, SOC 2 | 테넌트 데이터·캐시·컴퓨팅·KMS 격리 | [08. 클라우드와 테넌트 보안](08-클라우드와_테넌트_보안.md) |

---

## 4. 공통 문서 구조 (10개 섹션)

모든 노트는 실무 PRD 작성 시 곧바로 참조할 수 있도록 아래 10개 섹션으로 통일되어 있습니다.

1. 개념 및 목적
2. 보호 대상과 위험 유형
3. 관련 법률 및 국제 표준
4. 적용 대상과 적용 조건
5. 제품 설계 요구사항
6. 기술적·관리적 통제 방법
7. 검증 방법 및 증빙 자료
8. 기존 실습 예제 및 개념 노트 연결
9. PM·Designer·Engineer 책임 구분
10. 공식 출처 및 문서 버전

---

## 5. 우선 참고 공식 자료 (공개 자료 중심)

- [NIST Cybersecurity Framework (CSF 2.0)](https://www.nist.gov/cyberframework)
- [NIST AI Risk Management Framework (AI RMF)](https://www.nist.gov/itl/ai-risk-management-framework)
- [ISO/IEC 42001 — AI Management System](https://www.iso.org/standard/42001)
- [OWASP GenAI Security Project (LLM / Agentic AI Top 10)](https://genai.owasp.org/)
- [OWASP Application Security Verification Standard (ASVS)](https://owasp.org/www-project-application-security-verification-standard/)
- [KISA ISMS-P 인증제도](https://isms.kisa.or.kr/)
- [개인정보의 안전성 확보조치 기준 (법제처)](https://www.law.go.kr/%ED%96%89%EC%A0%95%EA%B7%9C%EC%B9%99/%EA%B0%9C%EC%9D%B8%EC%A0%95%EB%B3%B4%EC%9D%98%EC%95%88%EC%A0%84%EC%84%B1%ED%99%95%EB%B3%B4%EC%A1%B0%EC%B9%98%EA%B8%B0%EC%A4%80)
