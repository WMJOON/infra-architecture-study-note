---
title: 13. IAM과 Zero Trust
track: Track 1 (네트워크 · 보안 아키텍처)
order: 13
parent: "../../../docs/01-학습_로드맵.md"
prev: "[12-Bastion과 VPN](12-Bastion과_VPN.md)"
next: "[14-Logging과 Observability](14-Logging과_Observability.md)"
estimated_time: 30분
status: active
updated: 2026-12-21
tags: [학습자료, 인프라아키텍처, 보안, IAM, ZeroTrust, RBAC, ABAC, ReBAC, OAuth2, OIDC, Delegation]
---

# 13. IAM과 Zero Trust

> **트랙:** Track 1 (네트워크 · 보안 아키텍처) · **소요 시간:** 약 30분 · **이전:** [12-Bastion과 VPN](12-Bastion과_VPN.md) · **다음:** [14-Logging과 Observability](14-Logging과_Observability.md)

---

**IAM**(Identity and Access Management)은 시스템에 접근하는 주체의 신원을 관리하고, 해당 주체가 수행할 수 있는 행위의 범위를 통제하는 체계다. **Zero Trust**는 네트워크 위치나 기존 연결 여부만을 근거로 신뢰하지 않고, 신원과 접근 맥락을 지속적으로 검증해 최소한의 권한만 부여하는 보안 아키텍처 원칙이다.

- **네트워크 보안:** 어디에 접근할 수 있는가?
- **IAM:** 누가 무엇을 할 수 있는가?
- **Zero Trust:** 어떤 근거와 조건으로 접근을 허용할 것인가?

## 13.1 IAM의 기본 구성

IAM은 크게 **신원 관리**(Identity Management)와 **접근 관리**(Access Management)로 구분한다.

```mermaid
flowchart TD
    A[IAM] --> B[Identity Management]
    A --> C[Access Management]
    B --> D[사용자 및 서비스 신원]
    B --> E[자격 증명 관리]
    B --> F[계정 생명주기 관리]
    C --> G[인증]
    C --> H[인가]
    C --> I[접근 정책 및 감사]
```

| 개념 | 의미 | 사례 |
| :--- | :--- | :--- |
| Principal | 접근이나 권한의 주체 | 사용자, Agent, 서비스 |
| Identity | 주체를 식별하는 정보 | User ID, Service Account |
| Credential | 신원이나 권한을 증명하는 수단 | Password, Token, Certificate |
| Resource | 접근 대상 | API, DB, File |
| Action | 수행하려는 행위 | Read, Write, Delete |
| Permission | 특정 행위에 대한 권한 | 주문 조회 허용 |
| Policy | 권한 부여 및 제한 규칙 | 업무 시간에만 접근 허용 |
| Role | 직무나 기능에 따른 권한 집합 | 상담사, 관리자 |

## 13.2 Authentication과 Authorization

**인증**(Authentication)과 **인가**(Authorization)는 IAM의 두 핵심 단계다.

```mermaid
flowchart TD
    A[접근 요청] --> B{Authentication}
    B -->|신원 확인 성공| C{Authorization}
    B -->|실패| D[접근 거부]
    C -->|권한 있음| E[리소스 접근]
    C -->|권한 없음| D
```

| 구분 | 인증 (Authentication) | 인가 (Authorization) |
| :--- | :--- | :--- |
| 질문 | 누구인가? | 무엇을 할 수 있는가? |
| 목적 | 신원 확인 | 권한 검증 |
| 수단 | 비밀번호, MFA, 인증서 | Role, Permission, Policy |
| 사례 | 상담사 로그인 | 특정 고객의 주문 조회 |

예를 들어 상담 AI가 유효한 API 토큰을 보유하고 있더라도 해당 토큰에 주문 취소 권한이 없다면 주문 취소 API 호출은 거부되어야 한다. 인증에 성공했다는 사실이 모든 행위를 허용한다는 뜻은 아니다.

## 13.3 접근 제어 모델

IAM에서 권한을 표현하고 결정하는 대표적인 모델은 네 가지다.

| 모델 | 전체 명칭 | 권한 결정 기준 |
| :--- | :--- | :--- |
| ACL | Access Control List | 리소스별 접근 목록 |
| RBAC | Role-Based Access Control | 역할 |
| ABAC | Attribute-Based Access Control | 속성 및 조건 |
| ReBAC | Relationship-Based Access Control | 주체와 리소스의 관계 |

### RBAC — 역할 기반 접근 제어

역할 단위로 권한을 정의하고 사용자에게 역할을 부여한다. 직무와 책임이 명확하고 비교적 안정적인 조직에서 관리하기 쉽다.

| 권한 | 상담사 | 관리자 | AI Agent |
| :--- | :--- | :--- | :--- |
| 주문 조회 | O | O | O |
| 고객 정보 조회 | O | O | 제한 |
| 배송지 변경 | O | O | X |
| 환불 승인 | X | O | X |
| 계정 삭제 | X | O | X |

### ABAC — 속성 기반 접근 제어

사용자, 리소스, 행위 및 환경의 속성을 조합해 권한을 동적으로 결정한다.

```yaml
policy:
  effect: allow
  subject:
    role: customer_service_agent
    tenant: brand_a
  resource:
    type: order
    tenant: brand_a
  action: read
  condition:
    customer_verified: true
```

위 정책은 소속 브랜드(`brand_a`)의 주문에 한해 고객 인증(`customer_verified: true`)이 완료되었을 때만 조회를 허용하는 개념적 예시다. AI Agent 같은 멀티테넌트 서비스에서는 동일한 상담사 역할이라도 소속 브랜드, 고객 인증 상태, 처리 업무에 따라 세밀하게 권한을 분기해야 하므로 ABAC이 특히 유용하다.

### ReBAC — 관계 기반 접근 제어

주체와 리소스 사이의 그래프 관계를 통해 권한을 결정한다.

```mermaid
flowchart LR
    A[사용자] -->|memberOf| B[조직]
    B -->|owns| C[프로젝트]
    C -->|contains| D[문서]
```

사용자가 해당 조직의 구성원이라는 관계 경로를 근거로 문서 접근 권한을 판단할 수 있다. 실제로 문서 조회가 허용되는지는 관계에 기반한 별도의 인가 규칙에 의해 결정된다. ReBAC은 온톨로지의 관계 기반 표현 및 멀티홉(Multi-hop) 탐색과 구조적으로 밀접하게 연결된다.

## 13.4 OAuth 2.0과 OIDC

현대적인 서비스에서는 사용자나 외부 애플리케이션에 제한된 접근 권한을 위임하기 위해 **OAuth 2.0**과 **OpenID Connect**(OIDC)를 사용한다.

| 구분 | OAuth 2.0 | OIDC |
| :--- | :--- | :--- |
| 핵심 목적 | 접근 권한 위임 | 사용자 인증 |
| 주요 토큰 | Access Token | ID Token |
| 대표 질문 | 어떤 리소스에 접근할 수 있는가? | 로그인한 사용자는 누구인가? |
| 활용 사례 | Google Drive 파일 접근 권한 위임 | Google 계정으로 로그인 |

개인 AI Agent가 사용자의 Google Calendar에 접근하는 흐름은 다음과 같다.

```mermaid
flowchart TD
    A[사용자] -->|권한 승인| B[Authorization Server]
    B -->|Access Token 발급| C[AI Agent]
    C -->|토큰을 사용한 요청| D[Calendar API]
    D -->|허용된 데이터 제공| C
```

사용자의 계정 비밀번호를 Agent에 직접 넘기지 않고도 **Scope**를 통해 제한된 권한만 위임할 수 있다.

| Scope 예시 | 의미 |
| :--- | :--- |
| `calendar.readonly` | 일정 조회 |
| `calendar.events` | 일정 관리 |
| `drive.readonly` | 파일 조회 |
| `mail.send` | 이메일 발송 |

> 위 Scope 문자열은 개념 설명을 위한 예시이며, 실제 명칭과 권한 범위는 서비스 제공자마다 다르다.

## 13.5 User Identity와 Workload Identity

AI Native 환경에서는 사람의 신원뿐만 아니라 소프트웨어·워크로드 자체의 신원 관리가 필수적이다.

| 구분 | User Identity | Workload Identity |
| :--- | :--- | :--- |
| 주체 | 사람 | 소프트웨어 및 워크로드 |
| 인증 수단 | 비밀번호, MFA 등 | 인증서, 서비스 토큰 등 |
| 예시 | 관리자 계정 | AI Agent, API 서버 |
| 관리 과제 | 입사, 직무 변경, 퇴사 | 배포, 실행, 종료, 권한 변경 |

AI Agent가 사용자의 장기 자격 증명을 그대로 공유하는 대신, Agent나 개별 실행 작업에 제한적이고 **수명이 짧은 자격 증명**(Short-lived Credential)을 발급하면 침해 시 피해 범위를 줄이고 실제 실행 주체를 명확히 추적할 수 있다.

## 13.6 Zero Trust

전통적인 경계 중심 보안(Perimeter-based Security)은 외부와 내부 네트워크를 구분하고 경계 방어에 집중한다. 반면 **Zero Trust**는 내부 네트워크에 위치한다는 사실만으로 접근을 신뢰하지 않는 원칙에서 출발한다.

| 판단 기준 | 전통적 경계 중심 보안 | Zero Trust |
| :--- | :--- | :--- |
| 신뢰의 근거 | 네트워크 경계 중심 | 신원, 정책, 접근 맥락 |
| 내부 시스템 | 상대적으로 신뢰 | 위치만으로 신뢰하지 않음 |
| 권한 범위 | 넓은 네트워크 접근 가능 | 최소 리소스 접근 지향 |
| 검증 시점 | 초기 연결 중심 | 세션 및 정책에 따른 재평가 |
| 침해 대응 | 외부 침입 방어 중심 | 내부 확산(Lateral Movement)까지 고려 |

Zero Trust가 모든 패킷이나 API 호출마다 사람이 다시 로그인해야 함을 뜻하는 것은 아니다. 세션과 자격 증명을 체계적으로 관리하면서 위험 신호와 정책 변화에 따라 접근 결정을 지속적으로 재평가하는 구조다.

## 13.7 Zero Trust Architecture의 구성

NIST SP 800-207이 정의하는 논리적 핵심 구성 요소는 세 가지다.

- **Policy Engine (PE):** 신원·정책·위험 정보를 종합해 접근 허용 여부를 판단
- **Policy Administrator (PA):** PE의 결정을 실제 통신 경로와 세션에 적용하도록 제어
- **Policy Enforcement Point (PEP):** 실제 리소스 앞에서 접근을 허용하거나 차단

```mermaid
flowchart TD
    ID[Identity 정보] --> PE[Policy Engine]
    PO[접근 정책] --> PE
    RI[위험 및 장치 상태] --> PE
    PE --> PA[Policy Administrator]
    PA --> PEP[Policy Enforcement Point]
    A[사용자 또는 Agent] --> PEP
    PEP --> R[보호 대상 리소스]
```

| 구성 요소 | 역할 | Agent 서비스 적용 |
| :--- | :--- | :--- |
| PE | 정책 판단 | Tool 실행 허용 여부 판단 |
| PA | 결정 적용 관리 | 제한된 실행 경로·토큰 수립 |
| PEP | 정책 집행 | API Gateway에서 실행 차단 |
| Identity System | 신원 검증 | 사용자 및 Agent 식별 |
| Telemetry | 상태 정보 제공 | 실행 로그 및 위험 신호 수집 |

정책을 판단하는 시스템(PE)과 실제 실행을 강제하는 시스템(PEP)을 분리하면, LLM의 확률적 판단 결과가 검증 없이 그대로 권한 부여로 이어지는 위험을 구조적으로 차단할 수 있다.

## 13.8 Agentic AI의 위임 구조

일반적인 웹 서비스에서는 사용자가 직접 API를 호출하지만, Agentic AI에서는 권한의 주체와 실제 실행 주체가 분리된다. 이를 표현하기 위해 기존 IAM 개념에 **Actor**와 **Mandate**를 확장해 모델링할 수 있다.

| 개념 | 역할 | 예시 |
| :--- | :--- | :--- |
| Principal | 권한과 이해관계의 주체 | 고객 |
| Identity | 주체를 식별하는 정보 | 고객 ID |
| Credential | 신원 및 권한 증명 수단 | Access Token |
| Actor | 실제 행위를 수행하는 주체 | AI Agent |
| Mandate | 위임받은 업무 범위와 조건 | 주문 조회 및 배송 확인 |

> `Mandate`는 위임의 의미와 조건을 표현하기 위한 아키텍처 설계 개념이며, 모든 IAM 표준에서 동일한 명칭으로 정의되는 것은 아니다.

```mermaid
flowchart TD
    P["Principal: 사용자"] -->|업무 위임| M[Mandate]
    P --> I[Identity]
    M --> A["Actor: AI Agent"]
    C[Credential] --> A
    A --> Q[정책 검증]
    M --> Q
    Q -->|허용된 업무 수행| R[Resource]
```

위임 구조가 안전하게 동작하려면 시스템은 다음 일곱 가지 질문에 일관되게 답할 수 있어야 한다.

1. 누가 업무를 위임했는가? (Principal)
2. 실제 실행한 Agent는 누구인가? (Actor)
3. 어떤 목적으로 권한이 부여되었는가? (Mandate)
4. 위임 범위를 벗어난 행위는 없었는가?
5. 재위임(Sub-delegation)이 가능한가?
6. 위임 권한은 언제 만료되는가?
7. 누가 해당 권한을 즉시 철회(Revoke)할 수 있는가?

## 13.9 의미적 권한과 기술적 권한

네트워크 보안과 IAM에 업무 의미 계층을 더하면 세 종류의 제약 계층이 완성된다.

| 제약 계층 | 핵심 질문 | 강제 수단 |
| :--- | :--- | :--- |
| Network Constraint | 해당 서버와 통신할 수 있는가? | Firewall, VPC |
| Access Constraint | 해당 API를 실행할 권한이 있는가? | IAM, Scope |
| Semantic Constraint | 해당 목적과 상황에서 실행해도 되는가? | 업무 정책, Mandate, Policy Engine |

예를 들어 환불 API 호출 권한을 가진 Agent라도 특정 고객의 환불 조건이 충족되지 않았다면 실행이 차단되어야 한다.

```mermaid
flowchart TD
    A[Agent의 환불 요청] --> B{네트워크 접근 허용?}
    B -->|Yes| C{API 실행 권한 있음?}
    C -->|Yes| D{환불 조건 충족?}
    D -->|Yes| E{사람의 승인 필요?}
    E -->|No| F[환불 실행]
    E -->|Yes| G[승인 요청]
    B -->|No| H[차단]
    C -->|No| H
    D -->|No| H
```

온톨로지와 SHACL은 이러한 업무 정책과 관계를 형식적으로 구조화하고 검증하는 데 활용할 수 있다. 다만 실제 행위를 차단하려면 검증 결과가 PEP 같은 실행 제어 시스템에 직접 연결되어야 한다.

## 13.10 Track 1 전체 접근 정책 계층 통합

지금까지 학습한 네트워크 보안 요소부터 IAM · Zero Trust까지 하나의 통합 제어 체계로 정리하면 다음과 같다.

| 계층 | 통제 기술 | 검증 대상 |
| :--- | :--- | :--- |
| 네트워크 구성 | VPC, Subnet | 네트워크 영역 |
| 경로 | Routing, NAT | 접근 가능 경로 |
| 통신 | Firewall | IP 및 Port |
| 통신 보호 | TLS | 기밀성, 무결성, 인증 |
| 접속 중계 | Bastion, Proxy, Gateway | 지정된 접근 경로 |
| 신원 | Authentication | 접근 주체 |
| 권한 | Authorization, IAM | 허용된 행위 |
| 업무 위임 | Mandate, Policy | 실행 목적 및 제약 |
| 실행 통제 | PEP, Human Approval | 정책의 실제 집행 |

Agentic AI에서 신뢰 가능한 위임을 구현한다는 것은 단순히 토큰을 발급하는 문제가 아니다. 위임된 범위 안에서만 행위가 가능하도록 네트워크 경로, 신원 검증, 의미적 정책, 실행 집행 지점 전체를 일관되게 설계하는 문제다.

---

## [3축 지식 정리]

- **원리 (What):** IAM은 신원 확인(Authentication)과 권한 검증(Authorization)을 통해 RBAC · ABAC · ReBAC 기반 접근 제어를 수행하며, Zero Trust는 네트워크 위치 대신 신원·맥락·위험을 지속 평가해 PE/PA/PEP 구조로 최소 권한을 집행한다.
- **보는 법 (How):** AI Agent 환경에서는 사람의 **User Identity**와 분리된 **Workload Identity** 및 단기 자격 증명을 확인하고, `Principal → Mandate → Actor → Resource` 위임 체인과 3계층 제약(Network · Access · Semantic)이 PEP에서 실제로 강제되는지 점검한다.
- **함정과 경계 (When / Limit):** 유효한 토큰(인증 성공)이나 API 호출 권한(Access Constraint)이 있다고 해서 업무적 적정성(Semantic Constraint)까지 보장되지는 않는다. 또한 LLM 자체에 정책 판단과 집행을 모두 맡기면 프롬프트 인젝션으로 권한 경계가 무너지므로, 판단(PE)과 집행(PEP)을 반드시 외부 결정적 시스템으로 분리해야 한다.
