---
title: 12. Bastion과 VPN (안전한 네트워크 접근)
track: Track 1 (네트워크 · 보안 아키텍처)
order: 12
parent: "../../../docs/01-학습_로드맵.md"
prev: "[11-Proxy와 Load Balancer](11-Proxy와_Load_Balancer.md)"
next: "[13-IAM과 Zero Trust](13-IAM과_Zero_Trust.md)"
estimated_time: 25분
status: active
updated: 2026-12-21
tags: [학습자료, 인프라아키텍처, 네트워크, 보안, Bastion, VPN, ZTNA, SplitTunnel, ExecutionGateway]
---

# 12. Bastion과 VPN (안전한 네트워크 접근)

> **트랙:** Track 1 (네트워크 · 보안 아키텍처) · **소요 시간:** 약 25분 · **이전:** [11-Proxy와 Load Balancer](11-Proxy와_Load_Balancer.md) · **다음:** [13-IAM과 Zero Trust](13-IAM과_Zero_Trust.md)

---

**Bastion**과 **VPN**은 외부에서 내부 네트워크에 안전하게 접근하기 위한 기술이다. 다만 접근을 제공하는 범위와 방식에 차이가 있다.

- **Bastion:** 특정 내부 시스템에 접근하기 위한 관리용 중계 서버
- **VPN:** 암호화된 터널을 통해 사설 네트워크에 연결하는 기술

## 12.1 Bastion Host

**Bastion Host**는 내부 시스템에 대한 관리 목적의 접근을 중계하는 보안 거점이며, Jump Server 또는 Jump Host라고도 부른다.

```mermaid
flowchart LR
    A[관리자] -->|SSH| B
    subgraph VPC
        subgraph PublicSubnet ["Public Subnet"]
            B[Bastion Host]
        end
        subgraph PrivateSubnet ["Private Subnet"]
            C[API 서버]
            D[AI 서버]
            E[Database]
        end
        B --> C
        B --> D
        B --> E
    end
```

관리자는 내부 서버에 직접 접속하지 않고 Bastion을 경유한다. 이를 통해 다음 보안 정책을 단일 관문에 집중 적용할 수 있다.

- 관리자 인증 및 다중 인증(MFA)
- 접속 가능 IP 제한
- 서버별 접근 권한 관리
- 접속 기록 및 감사
- 세션 시간 관리

다만 세션 기록이나 다중 인증은 Bastion을 단순히 설치하는 것만으로 자동 제공되지 않으며 별도의 보안 구성을 결합해야 한다.

## 12.2 Bastion의 접근 정책

AI Agent 운영 환경에서 시스템별 접근 조건을 다음과 같이 정의할 수 있다.

| 시스템 | IP 주소 | 접근 조건 |
| :--- | :--- | :--- |
| Bastion | `10.0.1.10` | 인가된 관리자 |
| API 서버 | `10.0.2.10` | Bastion을 통한 관리 접근 |
| AI 서버 | `10.0.2.20` | Bastion을 통한 관리 접근 |
| PostgreSQL | `10.0.3.10` | 인가된 애플리케이션 및 관리 경로 |

AI 서버의 SSH 접근 정책을 개념적으로 표현하면 다음과 같다.

```yaml
source: 10.0.1.10/32
destination: 10.0.2.20/32
protocol: TCP
port: 22
action: ALLOW
```

Bastion의 IP에서 시작된 SSH 연결만 허용하고 나머지 관리용 접근 경로는 모두 차단하는 구조다. 이 구성에서는 Bastion 자체의 보안 강화(Hardening)가 매우 중요하다. 여러 내부 시스템으로 접근할 수 있는 관문이므로 침해되었을 때 영향 범위(Blast Radius)가 커질 수 있기 때문이다.

## 12.3 VPN

**VPN**(Virtual Private Network)은 공용 네트워크를 통해 두 시스템이나 네트워크 사이에 암호화된 통신 터널을 구성하는 기술이다.

```mermaid
flowchart LR
    A[관리자 PC] --> B[VPN Client]
    B ==>|암호화된 터널| C[VPN Gateway]
    subgraph InternalNet ["내부 네트워크"]
        C --> D[API 서버]
        C --> E[AI 서버]
        C --> F[Database]
    end
```

회사 외부에서 VPN에 접속하면 사전에 허용된 내부 네트워크 자원과 통신할 수 있다. 다만 VPN에 연결되었다고 해서 내부의 모든 시스템에 접근할 수 있어서는 안 되며, 라우팅·방화벽·사용자 권한으로 접근 범위를 별도로 제한해야 한다.

## 12.4 VPN의 종류

### Remote Access VPN

개별 사용자의 컴퓨터를 조직의 사설 네트워크에 연결한다. 재택근무, 클라우드 서버 관리, 사내 서비스 접근 등에 사용한다.

```mermaid
flowchart LR
    A[재택근무자] --> C[VPN Gateway]
    B[외부 출장자] --> C
    C --> D[회사 네트워크]
```

### Site-to-Site VPN

서로 떨어져 있는 두 네트워크를 연결한다. 예를 들어 회사의 온프레미스 상담 시스템과 클라우드의 AI 추론 서버를 연결할 때 활용한다.

```mermaid
flowchart LR
    subgraph Office
        A[사내 시스템] --> B[VPN Gateway]
    end
    B ==>|암호화된 터널| C
    subgraph CloudVPC ["Cloud VPC"]
        C[VPN Gateway] --> D[AI 시스템]
    end
```

| 구분 | Remote Access VPN | Site-to-Site VPN |
| :--- | :--- | :--- |
| 연결 대상 | 사용자와 네트워크 | 네트워크와 네트워크 |
| 대표 용도 | 원격 근무 | 하이브리드 클라우드 |
| 연결 단위 | 개별 사용자 또는 장치 | 네트워크 영역 (CIDR) |
| 접근 통제 | 사용자·장치별 정책 | 네트워크별 정책 등 |

## 12.5 Full Tunnel과 Split Tunnel

VPN을 통해 어느 범위의 트래픽을 터널로 전달할지도 결정해야 한다.

| 구분 | Full Tunnel | Split Tunnel |
| :--- | :--- | :--- |
| 전달 범위 | 일반적으로 모든 인터넷 트래픽 | 지정된 사내·클라우드 네트워크 트래픽 |
| 외부 웹 접속 | 조직의 VPN 경유 | 로컬에서 직접 인터넷 접속 가능 |
| 중앙 보안 통제 | 상대적으로 용이 | 별도 엔드포인트 통제가 중요 |
| VPN 부하 | 상대적으로 높음 | 상대적으로 낮음 |

**Full Tunnel**

```mermaid
flowchart LR
    A[사용자] --> V[VPN]
    V --> B[사내 서버]
    V --> C[외부 인터넷]
```

**Split Tunnel**

```mermaid
flowchart LR
    A[사용자] --> V[VPN]
    V --> B[사내 서버]
    A --> C[외부 인터넷]
```

Full Tunnel과 Split Tunnel의 차이는 결국 어떤 목적지 대역에 어떤 라우팅 경로를 적용할 것인지에 관한 라우팅 설계 문제다.

## 12.6 Bastion과 VPN 비교

| 구분 | Bastion | VPN |
| :--- | :--- | :--- |
| 핵심 역할 | 관리 접속 중계 | 네트워크 연결 |
| 주요 접근 범위 | 지정된 서버 및 서비스 | 허용된 네트워크 자원 |
| 대표 통신 | SSH, RDP 등 | 다양한 IP 기반 통신 |
| 감사 단위 | 접속 및 관리 세션 | 네트워크 연결 및 트래픽 |
| 대표 사용자 | 인프라 관리자 | 임직원, 원격 사용자 |
| 주요 위험 | 중계 서버 침해 | 과도한 네트워크 접근 허용 |

Bastion과 VPN은 상황에 따라 서로 대체할 수도 있지만, 높은 보안 요구사항이 있는 환경에서는 계층적으로 함께 사용한다.

## 12.7 Bastion과 VPN을 함께 사용하는 구조

개인정보를 처리하는 운영 서버에는 VPN과 Bastion을 결합해 다단계 접근 통제를 적용한다.

```mermaid
flowchart TD
    A[관리자 PC] --> B[VPN 인증]
    B --> C[Private Network]
    C --> D[Bastion 인증]
    D --> E[대상 서버 접근 권한 확인]
    E --> F[운영 서버]
    F --> G[작업 및 감사 기록]
```

| 단계 | 검증 대상 |
| :--- | :--- |
| VPN | 조직 네트워크에 연결해도 되는가? |
| Bastion | 관리 접속을 수행해도 되는가? |
| 대상 서버 인증 | 해당 시스템에 접속해도 되는가? |
| 시스템 권한 | 특정 명령이나 작업을 수행해도 되는가? |
| 감사 로그 | 실제로 어떤 작업을 수행했는가? |

여기서 **네트워크 연결 권한**과 **업무 수행 권한**은 서로 독립적인 통제 계층이다.

## 12.8 베스천 우회 경로 문제

```mermaid
flowchart LR
    A[관리자] --> V[VPN]
    V --> B[Bastion]
    B -->|정상 경로| S[운영 서버]
    V -.->|우회 경로| S
```

회사 VPN에 연결된 관리자가 Bastion을 거치지 않고 운영 서버에 직접 SSH 접속할 수 있다면, 설계된 관리 접근 정책을 우회하는 경로가 존재하게 된다. VPN으로 인증된 사용자라 하더라도 조직의 정책이 Bastion 경유를 요구한다면 다음 핵심 통제가 모두 누락된다.

- 다중 인증(MFA)
- 서버별 접근 승인
- 세션 녹화
- 명령어 실행 기록
- 임시 접근 권한 및 만료
- 감사 추적(Accountability)

우회 경로의 위험성은 단순히 서버가 외부 인터넷에 공개되었는지 여부만으로 판단할 수 없다. **강제되어야 하는 보안 통제 지점이 누락되었는지**가 본질적인 판단 기준이다.

## 12.9 Zero Trust Network Access (ZTNA)

전통적인 VPN이 사용자에게 제한된 네트워크 대역 연결을 제공하는 방식이라면, **ZTNA**(Zero Trust Network Access)는 사용자의 신원, 장치 상태, 접근 맥락을 검증해 개별 애플리케이션·리소스 단위로 접근을 허용한다.

| 구분 | 전통적 VPN | ZTNA |
| :--- | :--- | :--- |
| 접근 단위 | 네트워크 | 애플리케이션 또는 리소스 |
| 핵심 판단 | 네트워크 연결 허용 여부 | 특정 리소스 접근 허용 여부 |
| 정책 기준 | 사용자, 네트워크 등 | 신원, 장치, 맥락, 위험 등 |
| 접근 범위 | 구성된 네트워크 범위 | 승인된 리소스 중심 |

현대적인 VPN도 세밀한 정책을 지원하므로 두 방식이 완전히 배타적인 것은 아니다. 기존 Bastion 운영의 부담과 키 관리 위험을 보완·대체하기 위해 다음과 같은 관리형 접근 솔루션이 널리 쓰인다.

- AWS Systems Manager Session Manager
- Google Cloud Identity-Aware Proxy (IAP)
- Azure Bastion
- Teleport

## 12.10 AI Agent와 안전한 접근 설계

사람의 관리 접근에 적용되는 Bastion · VPN 원칙은 AI Agent의 실행 접근에도 그대로 대응된다.

| 사람의 접근 | Agent의 접근 |
| :--- | :--- |
| 관리자 | AI Agent |
| VPN · Bastion | Agent Gateway · Execution Proxy |
| 사용자 계정 | Workload Identity |
| 접속 인증 | 자격 증명 검증 |
| 서버별 접근 권한 | Tool 및 API별 접근 권한 |
| 세션 로그 | Tool Call 및 실행 기록 |
| 임시 권한 | 만료 시간이 있는 Credential |

Agent에 운영 지원 기능을 제공하더라도 직접적인 네트워크 접근과 광범위한 관리자 권한을 함께 부여할 필요는 없다.

```mermaid
flowchart LR
    A[AI Agent] --> B[Execution Gateway]
    B --> C{정책 검증}
    C -->|허용| D[제한된 Tool 실행]
    C -->|승인 필요| E[Human Approval]
    C -->|금지| F[실행 차단]
```

신뢰 가능한 위임(Trusted Delegation)의 핵심은 모든 실행이 검증된 통제 지점(Execution Gateway)을 반드시 거치도록 강제하고, 이를 우회하는 직접 실행 경로가 존재하지 않음을 확인하는 데 있다.

---

## [3축 지식 정리]

- **원리 (What):** Bastion은 관리 세션을 단일 거점으로 집중해 인증·감사를 강제하는 중계 서버이고, VPN은 공용망 위에 암호화 터널을 형성해 사설 네트워크 연결을 제공하는 기술이다. ZTNA는 이를 네트워크 단위가 아닌 개별 리소스·맥락 단위로 정교화한 접근 모델이다.
- **보는 법 (How):** VPN 구성 시 **Full Tunnel vs Split Tunnel**의 라우팅 범위를 확인하고, 고위험 운영 서버는 VPN과 Bastion을 중첩하되 대상 서버의 방화벽에서 **Bastion IP 외 모든 관리 경로가 차단**되어 있는지 점검한다.
- **함정과 경계 (When / Limit):** VPN에 연결되었다고 내부망 전체에 직접 SSH가 열려 있으면 Bastion의 MFA·세션 녹화·감사 추적이 무력화된다. AI Agent 역시 직접 네트워크·DB 접근을 허용하지 않고 **Execution Gateway**를 강제 경유하도록 설계해야 우회 실행을 막을 수 있다.
