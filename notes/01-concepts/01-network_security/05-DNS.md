---
title: "05. DNS — 도메인 이름 해석과 서비스 추상화 계층"
track: Track 1 (네트워크 · 보안 아키텍처)
order: 5
parent: "../../../docs/01-학습_로드맵.md"
prev: "[04-TCP와_UDP](04-TCP와_UDP.md)"
next: "[06-HTTP와_TLS](06-HTTP와_TLS.md)"
estimated_time: "15분"
status: active
updated: 2026-12-21
tags: [인프라, 네트워크, DNS, TTL, 네임스페이스, Track1]
---

# 05. DNS

**DNS**(Domain Name System)는 사람이 이해하기 쉬운 도메인 이름을 컴퓨터가 통신할 수 있는 IP 주소 등으로 변환하는 분산형 이름 관리 시스템이다. 사용자가 `api.example.com`에 접속할 때 서버의 IP 주소를 직접 외우지 않아도 되는 이유는 DNS가 해당 도메인에 연결된 IP 주소를 조회해 주기 때문이다.

---

## 5.1 DNS의 기본 동작

DNS는 실제 서비스 요청(HTTP 트래픽 등)을 중계하는 장치가 아니다. 통신할 대상의 주소만 알려주는 **조회(Resolution) 계층**이며, IP 주소를 얻은 뒤의 실제 데이터 통신은 클라이언트와 대상 서버 간에 이루어진다.

```mermaid
sequenceDiagram
    participant C as 클라이언트
    participant D as DNS Resolver
    participant S as API 서버 (203.0.113.10)
    C->>D: 1. api.example.com의 IP 조회
    D-->>C: 2. 203.0.113.10 응답
    C->>S: 3. 203.0.113.10으로 직접 서비스 요청
    S-->>C: 4. 서비스 응답
```

---

## 5.2 DNS의 계층 구조

DNS는 전 세계 모든 도메인을 단일 서버에 모아 두지 않고, 관리 권한을 계층적으로 위임(Delegation)하는 분산 구조로 동작한다.

| 계층 | 역할 |
|---|---|
| Root | 최상위 도메인(TLD) 서버의 위치 안내 |
| TLD | `.com`, `.org`, `.kr` 등의 최상위 도메인 관리 |
| Authoritative DNS | 해당 도메인의 공식 DNS 레코드 제공 |
| Resolver | 클라이언트를 대신해 계층적 DNS 조회 수행 및 결과 캐싱 |

온톨로지 관점에서 보면 DNS는 **계층적 네임스페이스**와 **관리 권한의 위임**이라는 구조적 공통점을 가진다. 다만 DNS 계층은 개념의 의미를 분류하는 분류 체계(Taxonomy)가 아니라, 이름 공간과 운영 관리 권한을 구분하기 위한 체계다.

```mermaid
sequenceDiagram
    participant C as 클라이언트
    participant R as Recursive Resolver
    participant Root as Root DNS
    participant TLD as TLD DNS (.com)
    participant Auth as Authoritative DNS
    C->>R: 1. api.example.com 질의
    R->>Root: 2. .com 담당 서버 위치?
    Root-->>R: 3. TLD DNS 주소 응답
    R->>TLD: 4. example.com 담당 서버 위치?
    TLD-->>R: 5. Authoritative DNS 주소 응답
    R->>Auth: 6. api.example.com의 A 레코드?
    Auth-->>R: 7. 203.0.113.10 응답 (TTL 포함)
    R-->>C: 8. 203.0.113.10 반환 및 캐싱
```

---

## 5.3 주요 DNS 레코드

DNS는 도메인과 IPv4 주소 연결 외에도 다양한 유형의 레코드를 관리한다.

| 레코드 | 역할 | 설정 예시 |
|---|---|---|
| `A` | 도메인과 IPv4 주소 연결 | `api` → `203.0.113.10` |
| `AAAA` | 도메인과 IPv6 주소 연결 | `api` → `2001:db8::1` |
| `CNAME` | 다른 도메인 이름으로 별칭 연결 | `www` → `example.com` |
| `MX` | 메일 서버 지정 | `mail.example.com` |
| `TXT` | 도메인 소유권 및 인증 정보 기록 | SPF, 도메인 소유권 인증 |
| `NS` | 권한 있는 DNS 서버 지정 | `ns1.example.com` |
| `PTR` | IP 주소에서 도메인 이름 역조회 | Reverse DNS |

예를 들어 Google Workspace를 회사 도메인에 연결할 때 메일 수신을 위해 `MX` 레코드를, 도메인 소유권 검증과 발신자 인증(SPF 등)을 위해 `TXT` 레코드를 설정한다.

---

## 5.4 AI 서비스 적용 사례

하나의 AI 서비스에서도 외부 접점, 운영 관리, 내부 인프라를 도메인 네임스페이스로 구분할 수 있다.

| 도메인 예시 | 역할 | 노출 범위 |
|---|---|---|
| `example.com` | 사용자 웹 서비스 | 공개 |
| `api.example.com` | 외부 API Gateway | 공개 |
| `admin.example.com` | 운영자 관리 서비스 | 관리용 |
| `llm.internal.example.com` | 내부 AI 추론 서버 | 내부용 |
| `db.internal.example.com` | 내부 데이터베이스 | 내부용 |

이 구조의 핵심 장점은 **서버의 IP 주소가 바뀌더라도 서비스 도메인 이름은 그대로 유지**할 수 있다는 점이다. 예를 들어 AI 추론 서버를 GCP에서 AWS로 이전하더라도 적절한 DNS 및 인프라 설정을 통해 기존 API 주소를 변경 없이 유지할 수 있다.

---

## 5.5 TTL (Time To Live)

**TTL**(Time To Live)은 조회된 DNS 레코드를 Resolver가 캐시에 얼마나 오랫동안 보관할 수 있는지를 초 단위로 정의한다.

| 항목 | 예시 값 |
|---|---|
| Domain | `api.example.com` |
| Type | `A` |
| IP | `203.0.113.10` |
| TTL | `3,600초` (1시간) |

위 설정에서 Resolver는 조회 결과를 최대 1시간 동안 캐싱하므로 매번 Authoritative DNS 서버에 재조회할 필요가 없다. 서버 IP를 `203.0.113.20`으로 변경했을 때 TTL 설정에 따른 갱신 특성은 다음과 같다.

| TTL 설정 | IP 변경 후 캐시 갱신 특성 | 트레이드오프 |
|---|---|---|
| `300초` (5분) | 변경 직후 빠르게 새 IP 반영 | DNS 조회 빈도 증가 |
| `3,600초` (1시간) | 최대 1시간 경과 후 재조회로 새 IP 반영 | 조회 부하와 전파 속도의 절충 |
| `86,400초` (24시간) | 최대 24시간 동안 기존 IP가 반환될 수 있음 | 조회 부하 감소, 긴급 전환 지연 |

> 실제 운영 환경에서는 각 Resolver의 캐싱 시점과 정책이 서로 다르므로, 전 세계 클라이언트에 새 주소가 반영되는 시점은 균일하지 않다.

---

## 5.6 DNS와 보안

DNS는 용도에 따라 **공개 DNS**(Public DNS)와 **내부 DNS**(Private DNS)로 분리해 운영할 수 있다. 예를 들어 내부 AI 서버의 도메인을 사설 네트워크 내부에서만 조회되도록 제한하는 방식이다.

그러나 DNS에서 내부 서버의 도메인을 숨기는 것만으로는 접근을 차단할 수 없다. 공격자나 내부 프로세스가 IP 주소를 이미 알고 있다면 DNS 조회를 건너뛰고 직접 통신을 시도할 수 있기 때문이다. 실질적인 접근 통제는 반드시 방화벽, 라우팅 정책, 인증 및 권한 제어로 강제해야 한다.

---

## 5.7 기획 및 아키텍처 관점의 핵심

DNS는 시스템의 물리적·논리적 배치가 바뀌더라도 서비스의 이름을 유지할 수 있도록 **서비스 식별자와 네트워크 주소를 분리하는 추상화 계층**이다. API 의존성 설계, 마이크로서비스, Agent 간 통신 구조에서도 IP 하드코딩 대신 도메인 기반 참조를 유지하는 것이 변경 내성을 높인다.

| 개념 | 역할 |
|---|---|
| DNS | 이름으로 통신 대상 주소 조회 |
| IP | 통신 대상의 네트워크 주소 |
| Port | 통신할 서비스 지정 |
| TCP / UDP | 데이터 전송 방식 결정 |
| Firewall | 통신 허용 여부 결정 |

---

## [3축 지식 정리]

### 원리 (What)
- DNS는 도메인 이름을 IP 주소나 서비스 레코드(`A`, `AAAA`, `CNAME`, `MX`, `TXT` 등)로 변환하는 계층적·분산형 이름 해석 시스템이다.
- Resolver는 **TTL** 시간 동안 조회 결과를 캐싱해 조회 부하를 줄인다.

### 보는 법 (How)
- 도메인 네임스페이스 설계를 보고 공개 서비스와 내부 전용 서비스(`*.internal.*`)가 구분되어 있는지 확인한다.
- 서버 이전이나 장애 전환(Failover) 계획 수립 시 해당 도메인의 TTL 값을 사전에 점검하고 필요하면 미리 낮춘다.

### 함정과 경계 (When / Limit)
- DNS는 트래픽을 전달하지 않으며 보안 경계도 아니다. Private DNS로 이름을 숨겨도 IP 직접 접근은 막지 못한다.
- TTL이 길게 설정된 상태에서 긴급히 서버 IP를 교체하면 캐시 만료 전까지 구 서버로 트래픽이 계속 유입된다.
