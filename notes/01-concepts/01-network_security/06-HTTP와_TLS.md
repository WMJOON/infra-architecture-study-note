---
title: "06. HTTP와 TLS — 애플리케이션 통신 규약과 전송 암호화"
track: Track 1 (네트워크 · 보안 아키텍처)
order: 6
parent: "../../../docs/01-학습_로드맵.md"
prev: "[05-DNS](05-DNS.md)"
next: "[07-Routing](07-Routing.md)"
estimated_time: "20분"
status: active
updated: 2026-12-21
tags: [인프라, 네트워크, HTTP, TLS, HTTPS, mTLS, 멱등성, Track1]
---

# 06. HTTP와 TLS

**HTTP**(Hypertext Transfer Protocol)는 클라이언트와 서버가 정보를 주고받는 규칙이며, **TLS**(Transport Layer Security)는 통신 과정에서 데이터를 보호하는 보안 프로토콜이다. HTTP가 "무엇을 어떻게 전달할 것인가"를 정의한다면, TLS는 "그 전달 과정을 어떻게 안전하게 보호할 것인가"를 담당한다.

---

## 6.1 HTTP

HTTP는 기본적으로 **요청**(Request)과 **응답**(Response) 구조로 동작하는 **애플리케이션 계층**(Application Layer) 프로토콜이다. 사용자가 주문 내역을 조회하거나 AI Agent가 외부 API를 호출하는 행위가 모두 HTTP 통신의 대표적인 사례다. TCP나 QUIC이 데이터를 운반하는 수단이라면, HTTP는 그 안에 실리는 메시지의 구조와 처리 규칙을 정의한다.

---

## 6.2 HTTP 요청과 응답의 구조

HTTP/1.1 기반의 주문 조회 API 통신 예시는 다음과 같다.

**Request**

```http
GET /orders/123 HTTP/1.1
Host: api.example.com
Authorization: Bearer <token>
Accept: application/json
```

**Response**

```http
HTTP/1.1 200 OK
Content-Type: application/json

{
  "order_id": 123,
  "status": "shipped",
  "delivery_company": "CJ Logistics"
}
```

HTTP 메시지는 다음 다섯 요소로 구성된다.

| 구성 요소 | 역할 |
|---|---|
| Method | 수행하려는 행위 지정 |
| Path | 대상 리소스의 위치 지정 |
| Header | 인증, 콘텐츠 유형 등의 부가 메타정보 |
| Body | 전달할 실제 데이터 (`GET` 등에서는 생략 가능) |
| Status Code | 서버의 처리 결과 표시 |

---

## 6.3 HTTP Method와 안전성 · 멱등성

Method는 클라이언트가 서버 리소스에 대해 어떤 행위를 요청하는지 나타낸다.

| Method | 의미 | 실무 예시 | 안전성 (Safety) | 멱등성 (Idempotency) |
|---|---|---|---|---|
| `GET` | 리소스 조회 | 주문 내역 조회 | O | O |
| `POST` | 데이터 제출 및 처리 | 신규 주문 생성 | X | 일반적으로 X |
| `PUT` | 리소스 전체 교체 | 고객 정보 교체 | X | O |
| `PATCH` | 리소스 부분 수정 | 배송지 변경 | X | 보장되지 않음 |
| `DELETE` | 리소스 삭제 | 등록된 배송지 삭제 | X | O |

AI Agent를 설계할 때 **안전성**(Safety)과 **멱등성**(Idempotency)은 핵심 기준이다.

- **안전성**: 요청의 의도된 의미가 서버의 상태를 변경하지 않는 특성이다.
- **멱등성**: 동일한 요청을 여러 번 수행해도 의도된 최종 효과가 한 번 수행한 것과 동일한 특성이다.

> 실제 API 구현이 HTTP 표준의 안전성·멱등성 의미를 그대로 준수하는지는 별도로 검증해야 한다.

예를 들어 Agent가 신규 주문 생성(`POST`) 요청을 보낸 뒤 네트워크 지연으로 응답을 받지 못했을 때 무조건 재시도하면 중복 주문이 발생할 수 있다. 이러한 변경성 API에는 **멱등성 키**(Idempotency Key)를 도입해 중복 처리를 방지하는 설계가 필요하다.

---

## 6.4 HTTP Status Code와 Agent 예외 처리

Status Code는 서버의 요청 처리 결과를 세 자리 숫자로 표현한다.

| 범위 | 의미 |
|---|---|
| `1xx` | 처리 진행에 관한 정보 |
| `2xx` | 성공 |
| `3xx` | 리다이렉션 |
| `4xx` | 클라이언트 요청 관련 오류 |
| `5xx` | 서버 관련 오류 |

Agentic Workflow를 설계할 때는 상태 코드에 따른 결정적 예외 처리가 중요하다. 예를 들어 `429`(요청 한도 초과) 응답을 받으면 `Retry-After` 헤더와 재시도 정책에 따라 대기 후 재호출하도록 규칙 기반으로 분기한다. 이처럼 표준 상태 코드로 판별 가능한 예외 처리까지 모두 LLM 추론에 맡길 필요는 없다.

---

## 6.5 TLS와 HTTPS

일반적인 평문 HTTP 통신은 데이터를 암호화하지 않으므로, 보호되지 않은 네트워크 구간에서 통신 내용이 도청되거나 변조될 위험이 있다. HTTP에 TLS를 적용한 것이 **HTTPS**다.

TLS는 다음 세 가지 핵심 보안 속성을 제공한다.

| 속성 | 의미 |
|---|---|
| 기밀성 (Confidentiality) | 제3자가 통신 내용을 읽지 못하도록 암호화로 보호 |
| 무결성 (Integrity) | 전송된 데이터의 무단 변조 여부를 탐지 |
| 인증 (Authentication) | 통신 상대의 신원을 검증 |

---

## 6.6 TLS Handshake

**TLS Handshake**는 암호화된 통신을 시작하기 전에 통신 상대의 신원을 확인하고 암호화에 사용할 세션 키를 수립하는 절차다.

```mermaid
sequenceDiagram
    participant C as 클라이언트
    participant S as 서버
    C->>S: 1. ClientHello (지원 TLS 버전 · 암호화 방식 제안)
    S->>C: 2. ServerHello + 서버 인증서 (CA 서명 포함)
    Note over C: CA 신뢰 체계로 서버 인증서 검증
    C->>S: 3. 키 교환 및 암호화 세션 키 수립
    C<<->>S: 4. 암호화된 HTTP 데이터 교환
```

> 위 다이어그램은 TLS 연결 수립 과정을 개념적으로 단순화한 것이며, 실제 메시지 왕복 횟수와 교환 방식은 TLS 버전(1.2 vs 1.3)과 인증 방식에 따라 달라진다.

서버의 **인증서**(Certificate)는 해당 서버가 특정 도메인의 정당한 통신 상대임을 증명하며, 이에 대한 신뢰는 **인증 기관**(CA, Certificate Authority)과 인증서 체계를 통해 검증한다.

---

## 6.7 AI 서비스에서의 TLS 적용 범위

외부 구간에만 HTTPS를 적용했다고 해서 전체 통신 경로가 자동으로 암호화되지는 않는다.

```mermaid
flowchart LR
    subgraph A["구성 A: 외부 통신만 암호화 (TLS Termination)"]
        direction LR
        U1["사용자"] -->|"HTTPS"| N1["Nginx"]
        N1 -->|"HTTP (평문)"| S1["내부 AI 서버"]
    end
    subgraph B["구성 B: 내부 구간도 별도 TLS 적용"]
        direction LR
        U2["사용자"] -->|"HTTPS"| N2["Nginx"]
        N2 -->|"HTTPS (별도 TLS)"| S2["내부 AI 서버"]
    end
```

- **구성 A**: 리버스 프록시(Nginx 등)에서 TLS 연결을 종료하는 **TLS Termination** 방식이다.
- **구성 B**: Nginx 이후 내부 서버와도 별도의 TLS 연결을 수립한다. 다만 Nginx에서 요청을 한 번 복호화해 처리하므로, 사용자와 최종 서버 사이의 직접적인 종단 간 암호화(E2E Encryption)와는 구분해야 한다.

AI Agent 서비스처럼 고객 개인정보와 민감 데이터를 처리하는 서비스에서는 외부 구간뿐 아니라 내부 서비스 간 통신의 암호화 정책도 함께 검토해야 한다.

---

## 6.8 mTLS (Mutual TLS)

일반적인 HTTPS(단방향 TLS)에서는 클라이언트가 서버의 인증서를 검증해 서버 신원을 확인한다. **mTLS**(Mutual TLS)는 여기서 한 단계 더 나아가 서버도 클라이언트의 인증서를 검증하는 양방향 신원 검증 방식이다.

| 방식 | 검증 방향 | 의미 |
|---|---|---|
| TLS | 클라이언트 → 서버 | 서버 신원 검증 |
| mTLS | 클라이언트 ↔ 서버 | 양방향 신원 검증 |

mTLS는 마이크로서비스나 AI Agent 간 내부 통신에서 서로 인가된 시스템인지 확인하는 강력한 기반이 된다. 다만 mTLS가 상대의 **신원**(인증, Authentication)을 검증한다고 해서 모든 업무 행위가 허용되는 것은 아니므로, 구체적인 **권한**(인가, Authorization)은 별도로 설계해야 한다.

---

## 6.9 네트워크 계층 구조 요약

지금까지 학습한 개념을 계층 구조로 정리하면 다음과 같다.

| 계층 | 프로토콜 · 요소 | 역할 |
|---|---|---|
| Application Layer | HTTP / DNS | 정보 교환 규칙과 도메인 이름 조회 |
| Security (개념 표기) | TLS | 통신 암호화 및 상대 신원 인증 |
| Transport Layer | TCP / UDP · Port | 데이터 전송 방식과 서비스 식별 |
| Network Layer | IP · Subnet | 네트워크 주소와 영역 구분 |
| Link Layer | Ethernet / Wi-Fi | 로컬 네트워크를 통한 물리적 전송 |

> TLS는 TCP 기반 HTTPS의 동작을 이해하기 쉽게 별도 행으로 표시했으며, OSI 모델의 독립된 정식 계층을 의미하지는 않는다.

API를 한 번 호출하는 단순한 행위 뒤에도 DNS 주소 조회, TCP 연결 수립, TLS 신원 검증 및 암호화, HTTP 요청·응답 처리라는 다층 절차가 순차적으로 동작한다.

---

## [3축 지식 정리]

### 원리 (What)
- HTTP는 Request/Response·Method·Status Code로 애플리케이션 통신 규칙을 정의하며, TLS는 기밀성·무결성·인증을 제공해 HTTPS 통신을 보호한다.
- mTLS는 클라이언트와 서버가 서로 인증서를 검증하는 양방향 인증 메커니즘이다.

### 보는 법 (How)
- Agent가 호출하는 API 명세에서 Method의 안전성·멱등성 여부를 먼저 확인하고, 비멱등 요청(`POST` 등)에 멱등성 키와 상태 코드별 예외 처리(`429`, `5xx`)가 설계되어 있는지 점검한다.
- 아키텍처 구성도에서 TLS가 어디서 종료(TLS Termination)되는지, 내부 구간까지 암호화되는지 구간별로 추적한다.

### 함정과 경계 (When / Limit)
- 외부 구간에 HTTPS를 붙였다고 내부 평문 구간까지 안전해지지 않는다.
- 비멱등 API를 단순 재시도하면 중복 주문·중복 결제 같은 데이터 오염이 발생한다.
- mTLS는 인증(Authentication) 수단일 뿐 인가(Authorization)가 아니므로, 서비스별 행위 권한 통제를 별도로 두어야 한다.
