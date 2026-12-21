---
title: 09. VPC (Virtual Private Cloud)
track: Track 1 (네트워크 · 보안 아키텍처)
order: 9
parent: "../../../docs/01-학습_로드맵.md"
prev: "[08-NAT](08-NAT.md)"
next: "[10-Firewall](10-Firewall.md)"
estimated_time: 25분
status: active
updated: 2026-12-21
tags: [학습자료, 인프라아키텍처, 네트워크, 보안, VPC, Subnet, SecurityGroup, NACL, BlastRadius]
---

# 09. VPC (Virtual Private Cloud)

> **트랙:** Track 1 (네트워크 · 보안 아키텍처) · **소요 시간:** 약 25분 · **이전:** [08-NAT](08-NAT.md) · **다음:** [10-Firewall](10-Firewall.md)

---

**VPC**(Virtual Private Cloud)는 클라우드 환경에서 사용자가 독립적으로 구성하고 관리할 수 있는 논리적으로 격리된 가상 네트워크다. 앞서 다룬 IP, Subnet, CIDR, Routing, NAT, Firewall을 조합해 하나의 서비스 인프라를 구성하는 공간이다.

## 9.1 VPC의 기본 개념

AWS나 GCP의 물리적 인프라는 여러 고객이 공유하지만, 각 고객은 논리적으로 분리된 네트워크를 구성할 수 있다. 서로 분리된 VPC에서는 동일한 사설 IP 주소 범위를 중복해 사용할 수도 있다. 다만 두 VPC를 추후 연결(Peering 등)할 계획이 있다면 주소 범위(CIDR)가 겹치지 않도록 설계해야 한다.

## 9.2 VPC를 구성하는 요소

클라우드 제공자마다 자원 명칭과 적용 범위는 다소 다르므로, 아래 표는 AWS 기준으로 정리한다.

| 구성 요소 | 역할 |
| :--- | :--- |
| CIDR | 전체 네트워크의 주소 범위 정의 |
| Subnet | 네트워크를 역할별로 분할 |
| Route Table | 목적지에 따른 이동 경로 결정 |
| Internet Gateway | 인터넷 통신 경로 제공 |
| NAT Gateway | 사설 네트워크의 외부 통신 지원 |
| Firewall | 네트워크 접근 통제 |
| Endpoint | 지원되는 클라우드 서비스에 사설 경로로 접근 |
| Flow Log | 네트워크 통신 메타데이터 기록 |

## 9.3 AI 서비스 VPC 설계 사례

AI Agent 서비스를 클라우드에서 운영할 때 계층별로 서브넷을 분리한 전형적인 3-Tier VPC 구조는 다음과 같다.

```mermaid
flowchart LR
    U[외부 사용자] --> LB
    ADM[관리자 허용 IP] --> B

    subgraph VPC ["VPC"]
        subgraph PUB ["Public Subnet"]
            LB[Load Balancer]
            B[Bastion]
            NAT[NAT Gateway]
        end
        subgraph APP ["Application Subnet"]
            API[API 서버]
            AG[Agent Orchestrator]
            LLM[AI 추론 서버]
        end
        subgraph DATA ["Data Subnet"]
            PG[(PostgreSQL)]
            RD[(Redis)]
            VDB[(Vector DB)]
        end

        LB --> API
        API --> AG
        AG --> LLM
        AG --> PG
        AG --> RD
        AG --> VDB
        B -.->|관리 SSH| AG
        AG -->|외부 API| NAT
    end
```

- **Public Subnet:** 외부 인터넷과 연결되는 경로가 있는 구역이다. 사용자 요청을 수신하는 Load Balancer, 관리자 접속 관문인 Bastion, 내부 서버의 외부 인터넷 연결을 지원하는 NAT Gateway를 배치한다. 공개 서브넷에 속한다고 해서 모든 자원에 인터넷에서 직접 접근할 수 있는 것은 아니며, 공인 IP 할당과 접근 허용 정책이 함께 충족되어야 한다.
- **Application Subnet:** 실제 서비스의 비즈니스 로직과 AI 처리를 담당하는 구역이다. API 서버, Agent Orchestrator, AI 추론 서버를 배치한다. 외부 사용자가 이 서버들에 직접 접근하지 않고 Load Balancer 등 지정된 진입점만 이용하도록 설계한다.
- **Data Subnet:** 고객 데이터 및 서비스 상태를 보관하는 구역이다. PostgreSQL, Redis, Vector Database를 배치한다. 애플리케이션 계층과 필요한 관리 경로만 접근하도록 통제하고, 특별한 필요가 없다면 직접적인 인터넷 경로를 제거한다.

## 9.4 Security Group과 Network ACL

AWS VPC에서는 대표적으로 **Security Group**과 **Network ACL**(NACL)을 사용해 통신을 제어한다.

| 구분 | Security Group | Network ACL |
| :--- | :--- | :--- |
| 적용 단위 | 네트워크 인터페이스 (ENI) | 서브넷 (Subnet) |
| 규칙 유형 | 허용 규칙 (Allow only) | 허용 및 차단 규칙 (Allow / Deny) |
| 연결 상태 추적 | Stateful | Stateless |
| 응답 트래픽 | 허용된 연결의 응답 자동 허용 | 응답 방향의 규칙도 별도 필요 |

**Stateful**이란 연결 상태를 기억한다는 뜻이다. 예를 들어 사용자 요청이 Security Group에서 허용되었다면, 해당 연결에 대한 응답 트래픽은 반대 방향의 허용 규칙을 따로 작성하지 않아도 자동으로 전달된다.

```mermaid
flowchart LR
    Req["외부 요청 (TCP 443)"] --> NACL["Network ACL (서브넷 경계 · Stateless)<br>Inbound/Outbound 규칙 각각 평가"]
    NACL --> SG["Security Group (ENI 경계 · Stateful)<br>허용된 요청의 응답은 자동 허용"]
    SG --> Srv["API / AI Agent 서버"]
```

## 9.5 서비스 간 접근 정책

앞선 AI 서비스 VPC의 허용 접근 정책을 출발지·목적지·포트 단위로 정의하면 다음과 같다.

| 출발지 (Source) | 목적지 (Destination) | Port (TCP) |
| :--- | :--- | :--- |
| 외부 사용자 | Load Balancer | `443` |
| Load Balancer | API 서버 | `8000` |
| API 서버 | Agent 서버 | `8000` |
| Agent 서버 | AI 추론 서버 | `11434` |
| Agent 서버 | PostgreSQL | `5432` |
| Agent 서버 | Redis | `6379` |
| 관리자 허용 IP | Bastion | `22` |
| Bastion | Agent 서버 | `22` |

> 위 표는 명시된 직접 연결만 허용하는 네트워크 정책의 예시이다. 중계 서비스를 통한 간접 접근, 응답 트래픽, 개별 시스템의 애플리케이션 인증은 별도로 고려해야 한다.

## 9.6 VPC 간 연결

VPC는 기본적으로 서로 격리되어 있지만, 필요한 경우 다음 수단으로 연결을 구성한다.

| 연결 방식 | 설명 |
| :--- | :--- |
| VPC Peering | 두 VPC 간 직접 사설 연결 |
| Transit Gateway | 여러 VPC와 온프레미스 네트워크를 중앙 허브에서 연결 |
| VPN | 공용망 위에 암호화된 네트워크 터널 구성 |
| Private Endpoint | 특정 클라우드·파트너 서비스에 공용 인터넷을 거치지 않고 사설 접근 |

예를 들어 운영 환경과 개발 환경을 별도의 VPC로 격리하면, 개발 시스템이 침해되었을 때 운영 시스템으로 확산되는 위험을 차단할 수 있다.

## 9.7 AI 시스템에서 VPC가 중요한 이유

AI 서비스는 일반 웹 서비스보다 훨씬 다양한 실행 환경과 민감 데이터에 동시에 접근한다.

- 외부 LLM API
- 자체 GPU 추론 서버
- Vector Database
- 고객 개인정보
- 업무 시스템 및 외부 Tool
- Agent 실행 환경

이 시스템들을 모두 동일한 네트워크 평면에 배치하고 광범위하게 통신을 허용하면, 단일 시스템이 침해되었을 때 피해가 전체로 확산된다. 장애나 침해의 영향 범위를 **Blast Radius**라고 한다. 네트워크 격리와 접근 제어의 목적은 공격 가능성을 낮추는 것뿐만 아니라, 침해가 발생했을 때 Blast Radius를 최소화하는 데 있다.

## 9.8 VPC와 온톨로지의 관계

API 온톨로지 기반의 의미적 설계와 VPC 기반의 네트워크 설계는 다음처럼 대응된다.

| 구분 | 의미적 설계 (Ontology) | 네트워크 설계 (VPC) |
| :--- | :--- | :--- |
| 주체 | Agent | 서버 및 네트워크 인터페이스 |
| 대상 | API 또는 리소스 | 목적지 IP 및 Port |
| 관계 | 접근 및 의존 관계 | 네트워크 연결 경로 |
| 제약 | 정책 및 실행 조건 | Security Group 및 Firewall |
| 검증 | SHACL 등 | 네트워크 정책 및 연결성 검사 |

온톨로지를 통해 Agent가 어떤 시스템에 접근해야 하는지 선언하고, VPC의 접근 정책을 통해 실제로 가능한 통신 범위를 물리적·논리적으로 제한할 수 있다. **의도된 접근 범위와 실제 접근 가능한 범위가 일치하는지 검증하는 것**이 보안 아키텍처의 핵심 과제다.

---

## [3축 지식 정리]

- **원리 (What):** VPC는 CIDR·Subnet·Route Table·Gateway·Firewall을 조합해 클라우드 내에 논리적으로 격리된 가상 네트워크를 구축하고, 계층 분리로 침해 영향 범위(Blast Radius)를 통제하는 기반 구조다.
- **보는 법 (How):** 워크로드를 Public · Application · Data 서브넷으로 분리하고, **Security Group(ENI·Stateful)** 과 **NACL(Subnet·Stateless)** 의 역할 차이 및 출발지-목적지-포트 매트릭스를 기준으로 허용 경로를 점검한다.
- **함정과 경계 (When / Limit):** VPC 간 향후 연결을 고려하지 않고 CIDR을 중복 설계하면 라우팅 충돌이 발생한다. 또한 온톨로지나 설계 문서에 선언된 접근 범위와 실제 배포된 VPC·Security Group 규칙 사이에 괴리가 생기면 우회 경로가 열리므로 지속적인 연결성 검증이 필요하다.
