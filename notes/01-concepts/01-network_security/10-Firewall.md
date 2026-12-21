---
title: 10. Firewall (방화벽과 트래픽 접근 통제)
track: Track 1 (네트워크 · 보안 아키텍처)
order: 10
parent: "../../../docs/01-학습_로드맵.md"
prev: "[09-VPC](09-VPC.md)"
next: "[11-Proxy와 Load Balancer](11-Proxy와_Load_Balancer.md)"
estimated_time: 25분
status: active
updated: 2026-12-21
tags: [학습자료, 인프라아키텍처, 네트워크, 보안, Firewall, WAF, DefenseInDepth, PolicyVerification, SHACL]
---

# 10. Firewall (방화벽과 트래픽 접근 통제)

> **트랙:** Track 1 (네트워크 · 보안 아키텍처) · **소요 시간:** 약 25분 · **이전:** [09-VPC](09-VPC.md) · **다음:** [11-Proxy와 Load Balancer](11-Proxy와_Load_Balancer.md)

---

**Firewall**(방화벽)은 사전에 정의된 보안 정책에 따라 네트워크 트래픽의 허용 여부를 결정하는 보안 장치 또는 소프트웨어다. Routing이 데이터의 이동 경로를 결정한다면, Firewall은 해당 경로를 통해 데이터가 이동해도 되는지 결정한다.

## 10.1 Firewall의 기본 구조

```mermaid
flowchart LR
    A[외부 사용자] --> B{Firewall}
    B -->|HTTPS 443 허용| C[웹 서버]
    B -->|SSH 22 차단| D[접근 거부]
    B -->|DB 5432 차단| D
```

방화벽은 네트워크 요청을 검사하고 정해진 정책에 따라 다음 동작 중 하나를 수행한다.

- **Allow:** 트래픽을 허용한다.
- **Drop:** 응답 없이 트래픽을 폐기한다.
- **Reject:** 트래픽을 거부하고 송신자에게 거부 정보를 전달한다.
- **Log:** 트래픽 및 정책 적용 결과를 기록한다. 로그 기록은 허용·차단 동작과 함께 적용할 수 있다.

## 10.2 Firewall Rule

방화벽 정책은 일반적으로 다음 속성을 조합해 정의한다.

| 속성 | 의미 | 예시 |
| :--- | :--- | :--- |
| Source | 출발지 | `10.0.1.0/24` |
| Destination | 목적지 | `10.0.2.10` |
| Protocol | 전송 프로토콜 | `TCP` |
| Port | 서비스 포트 | `5432` |
| Direction | 통신 방향 | `Inbound` |
| Action | 처리 방식 | `Allow` |
| Priority | 규칙 적용 우선순위 | `100` |

예를 들어 PostgreSQL 서버에 Agent 서버만 접근할 수 있도록 하는 개념적 정책은 다음과 같이 표현할 수 있다.

```yaml
rule:
  source: 10.0.1.20/32
  destination: 10.0.2.10/32
  protocol: TCP
  port: 5432
  action: ALLOW
```

> 위 YAML은 특정 제품의 설정 문법이 아닌 방화벽 정책의 개념적 표현이다.

이는 온톨로지에서 정의하는 Constraint와 구조적으로 유사하다. 다만 방화벽은 제약을 선언하는 데 그치지 않고 실제 네트워크 통신 경로에서 이를 강제한다.

## 10.3 Inbound와 Outbound

방화벽은 들어오는 통신과 나가는 통신을 모두 제어할 수 있다.

```mermaid
flowchart LR
    A[외부 사용자] -->|Inbound / Ingress| B[AI 서버]
    B -->|Outbound / Egress| C[외부 API]
```

| 구분 | Inbound | Outbound |
| :--- | :--- | :--- |
| 통신 방향 | 외부 → 내부 | 내부 → 외부 |
| 다른 명칭 | Ingress | Egress |
| 주요 목적 | 무단 접근 방지 | 무단 외부 통신 방지 |
| AI 서비스 사례 | 관리자 접속 제한 | 외부 LLM API 호출 제한 |
| 주요 위험 | 시스템 침입 | 개인정보 유출 |

특히 Agentic AI에서는 **Outbound(Egress) 통제**가 중요하다. Agent가 내부 고객 데이터를 조회할 수 있고 동시에 인터넷에도 자유롭게 접속할 수 있다면, 의도하지 않은 외부 데이터 전송이 발생할 수 있기 때문이다.

## 10.4 Stateful과 Stateless

방화벽이 통신의 연결 상태를 기억하는지에 따라 두 방식으로 구분한다.

- **Stateless Firewall:** 각 패킷을 독립적으로 검사한다. 요청과 응답이 동일한 연결에 속하는지 추적하지 않으므로 양방향 통신에 필요한 규칙을 각각 설정해야 한다.
- **Stateful Firewall:** 어떤 연결이 이미 허용되었는지 기억한다. 허용된 연결에 대한 응답 트래픽도 해당 연결의 일부로 인식해 자동 허용한다.

| 비교 | Stateless | Stateful |
| :--- | :--- | :--- |
| 연결 상태 추적 | X | O |
| 응답 트래픽 인식 | X | O |
| 관리 방식 | 개별 방향별 규칙 | 연결 단위 통제 가능 |
| 대표적인 AWS 사례 | Network ACL | Security Group |

## 10.5 방화벽의 종류

방화벽은 어느 네트워크 계층의 정보를 검사하는지에 따라 구분된다.

| 종류 | 검사 대상 | 활용 사례 |
| :--- | :--- | :--- |
| Packet Filtering Firewall | IP, Port, Protocol | SSH 접근 차단 |
| Stateful Firewall | 패킷 및 연결 상태 | 서버 간 통신 제한 |
| Application Firewall | 애플리케이션 통신 내용 | 특정 서비스 요청 제한 |
| WAF | HTTP 요청과 응답 | SQL Injection, XSS 방어 |
| NGFW | 연결 상태, 애플리케이션, 위협 정보 등 | 기업 네트워크 통합 보안 |

**WAF**(Web Application Firewall)는 일반 네트워크 방화벽과 달리 HTTP 요청의 본문과 헤더를 검사할 수 있다. 예를 들어 443번 포트의 HTTPS 접근 자체는 허용하더라도, TLS가 종료되어 HTTP 평문을 검사할 수 있는 위치에 있는 WAF가 SQL Injection·XSS 같은 공격 패턴을 탐지하고 차단한다.

```mermaid
flowchart LR
    A[Internet] --> B[Network Firewall]
    B -->|HTTPS 허용| C[WAF]
    C -->|정상 요청| D[API 서버]
    C -->|공격 패턴| E[차단]
```

다만 WAF가 모든 애플리케이션 취약점을 해결하거나 업무 수준의 권한을 검증해 주는 것은 아니다.

## 10.6 AI 서비스 방화벽 정책 사례

AI Agent 서비스를 구성할 때는 기본적으로 모든 접근을 차단하고 필요한 통신만 명시적으로 허용하는 **Default Deny** 정책을 적용한다. 이는 **최소 권한 원칙**(Principle of Least Privilege)을 네트워크 계층에 구현한 사례다.

| 출발지 | 목적지 | Port | 정책 |
| :--- | :--- | :--- | :--- |
| 외부 고객 | Load Balancer | `443` | 허용 |
| Load Balancer | API 서버 | `8000` | 허용 |
| API 서버 | Agent 서버 | `8000` | 허용 |
| Agent 서버 | AI 추론 서버 | `11434` | 허용 |
| Agent 서버 | PostgreSQL | `5432` | 허용 |
| Agent 서버 | Redis | `6379` | 허용 |
| Bastion | Agent 서버 | `22` | 허용 |
| 외부 인터넷 | PostgreSQL | `5432` | 차단 |
| 외부 인터넷 | Agent 서버 | `22` | 차단 |
| 기타 미정의 통신 | 전체 | 전체 | 기본 차단 |

## 10.7 베스천 우회 경로가 발생하는 이유

베스천(Bastion) 우회 문제는 네트워크 구조와 방화벽 정책의 관점에서 명확히 드러난다.

**정상적인 구성**

```mermaid
flowchart LR
    A[관리자] --> B[Bastion]
    B -->|SSH 허용| C[운영 서버]
    A -.->|SSH 차단| C
```

**우회 경로가 존재하는 구성**

```mermaid
flowchart LR
    A[관리자] --> B[Bastion]
    B -->|SSH 허용| C[운영 서버]
    A -->|별도 경로로 SSH 허용| C
```

Bastion을 구축했더라도 운영 서버의 실제 접근 정책에 다른 접속 경로가 열려 있다면, Bastion이 강제하는 감사 및 인증 정책을 우회할 수 있다. 따라서 다음 네 가지를 함께 검증해야 한다.

1. 실제로 도달 가능한 네트워크 경로
2. 적용된 방화벽 및 Security Group 정책
3. 서버 자체의 접근 통제 정책
4. 우회 경로에서의 인증 및 감사 기록 존재 여부

## 10.8 Firewall과 IAM의 차이

AI 시스템 설계에서는 네트워크 통제(Firewall)와 권한 통제(IAM)를 혼동하지 않아야 한다.

| 구분 | Firewall | IAM |
| :--- | :--- | :--- |
| 핵심 질문 | 통신할 수 있는가? | 행위를 수행할 권한이 있는가? |
| 통제 대상 | 네트워크 트래픽 | 사용자, Agent, 서비스의 권한 |
| 대표 조건 | IP, Port, Protocol | Identity, Role, Permission |
| 통제 사례 | DB 접속 허용 | DB 읽기(`SELECT`)만 허용 |

Agent 서버가 PostgreSQL의 5432번 포트에 접근할 수 있다고 해서 모든 테이블을 읽거나 삭제할 권한까지 가져서는 안 된다.

```mermaid
flowchart TD
    A[Agent] --> B{Firewall}
    B -->|네트워크 접근 허용| C{인증 및 인가}
    C -->|SELECT 허용| D[데이터 조회]
    C -->|DELETE 불허| E[요청 거부]
    B -->|네트워크 접근 불허| F[통신 차단]
```

이처럼 여러 계층에서 독립적인 보안 통제를 중첩 적용하는 방식을 **심층 방어**(Defense in Depth)라고 한다.

## 10.9 온톨로지 기반 보안 정책 검증

SHACL과 API 온톨로지를 보안 아키텍처에 응용하면, 정책의 선언·배포·관측 간 정합성을 형식적으로 검증할 수 있다.

| 구분 | 내용 |
| :--- | :--- |
| 의도된 정책 | Agent는 지정된 API에만 접근해야 한다. |
| 선언된 정책 | SHACL, 접근 정책, API 온톨로지 |
| 배포된 정책 | Firewall, IAM, Routing 설정 |
| 관측된 행위 | Flow Log, API Log, Audit Log |
| 검증 목표 | 의도와 실제 접근 범위의 일치 여부 |

이를 세 가지 집합으로 모델링할 수 있다.

- $P$: 정책상 허용된 접근 (Permitted)
- $R$: 실제 접근 가능한 경로 (Reachable)
- $O$: 관측된 접근 행위 (Observed)

$$
R - P = \text{정책상 비허용이나 실제 접근 가능한 경로 (잠재적 우회 경로)}
$$

$$
P - R = \text{정책상 허용했으나 실제로 접근 불가능한 경로 (설정 누락·장애)}
$$

$$
O - P = \text{관측된 정책 위반 행위 (실제 침해 또는 정책 일탈)}
$$

| 집합 연산 | 의미 | 운영적 해석 |
| :--- | :--- | :--- |
| $R - P$ | 정책에서 허용하지 않았지만 실제 접근 가능한 경로 | 잠재적 우회 경로(예: Bastion 우회) 탐색 |
| $P - R$ | 정책상 허용했지만 실제로 접근할 수 없는 경로 | 방화벽·라우팅 오설정으로 인한 서비스 장애 원인 |
| $O - P$ | 관측된 정책 위반 행위 | 사후 감사·침해 탐지 대상 (14장 Logging과 직결) |

여기서 $R - P$ 는 잠재적인 우회 경로를 사전에 탐지하는 핵심 지표다. 실제 분석에서는 네트워크 도달 가능성뿐만 아니라 인증과 권한을 포함한 접근 가능성의 범위를 먼저 정의해야 한다. 보안 정책을 선언하는 것과 실제 시스템이 그 정책을 준수하는지 검증하는 것은 서로 다른 문제다.

---

## [3축 지식 정리]

- **원리 (What):** Firewall은 Source · Destination · Protocol · Port · Direction 규칙으로 트래픽을 Allow/Drop/Reject하며, 계층별(L3/L4 Packet·Stateful, L7 WAF) 통제와 IAM을 결합해 심층 방어(Defense in Depth)를 구성한다.
- **보는 법 (How):** **Default Deny**를 기본값으로 두고 Inbound뿐 아니라 Agent의 **Outbound(Egress)** 규칙을 반드시 확인한다. 선언된 정책($P$), 실제 도달 가능 경로($R$), 관측된 로그($O$)의 차집합($R - P$, $P - R$, $O - P$)으로 정책 정합성을 검증한다.
- **함정과 경계 (When / Limit):** Bastion을 세웠더라도 별도 방화벽 규칙에 우회 경로($R - P$)가 남아 있으면 감사와 인증이 무력화된다. 또한 WAF나 네트워크 방화벽은 "통신 가능 여부"만 통제할 뿐, 허용된 포트 내에서 수행되는 업무 권한(`SELECT` vs `DELETE`)은 IAM과 애플리케이션 계층에서 별도로 강제해야 한다.
