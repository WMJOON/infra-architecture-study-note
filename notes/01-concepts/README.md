# 개념 노트 전체 목차 (`notes/01-concepts/`)

> **상위 목차:** [README.md](../../README.md) · [학습 로드맵](../../docs/01-학습_로드맵.md)
>
> **구성:** `Track 1` 네트워크 · 보안 아키텍처 **14편 완료** + `Track 2` 시스템 아키텍처 · 분산 설계 **1편 완료 / 12편 계획**

---

## Track 1. 네트워크 · 보안 아키텍처 (`01-network_security/`, 14편)

| 번호 | 노트 | 다루는 핵심 내용 |
|---|---|---|
| 1 | [01. IP 주소](01-network_security/01-IP_주소.md) | 공인 IP vs 사설 IP, 대역 분리, 식별자 vs 인증 |
| 2 | [02. Subnet과 CIDR](01-network_security/02-Subnet과_CIDR.md) | 서브넷 분할, CIDR 계산, 보안 정책 집합 표현 |
| 3 | [03. Port](01-network_security/03-Port.md) | 주요 포트 번호, Binding(`127.0.0.1` vs `0.0.0.0`), 방화벽 연동 |
| 4 | [04. TCP와 UDP](01-network_security/04-TCP와_UDP.md) | 3-Way Handshake, 신뢰성 vs 지연시간, AICC 워크로드 매핑 |
| 5 | [05. DNS](01-network_security/05-DNS.md) | 계층 구조, 레코드, TTL, Public vs Private DNS 보안 |
| 6 | [06. HTTP와 TLS](01-network_security/06-HTTP와_TLS.md) | HTTP 구조·멱등성·상태코드, TLS Handshake, mTLS |
| 7 | [07. Routing](01-network_security/07-Routing.md) | Routing Table, Longest Prefix Match, 도달 가능성 그래프 |
| 8 | [08. NAT](01-network_security/08-NAT.md) | PAT, SNAT vs DNAT, NAT Gateway, Agent Egress 통제 |
| 9 | [09. VPC](01-network_security/09-VPC.md) | 3단 VPC 설계, Security Group vs NACL, Blast Radius |
| 10 | [10. Firewall](01-network_security/10-Firewall.md) | Stateful/Stateless, WAF, 온톨로지 정책 검증($R-P$, $P-R$, $O-P$) |
| 11 | [11. Proxy와 Load Balancer](01-network_security/11-Proxy와_Load_Balancer.md) | Forward/Reverse Proxy, L4/L7 LB, AI Gateway·LLM 운영 지표 |
| 12 | [12. Bastion과 VPN](01-network_security/12-Bastion과_VPN.md) | Bastion vs VPN, ZTNA, AI Agent Execution Gateway |
| 13 | [13. IAM과 Zero Trust](01-network_security/13-IAM과_Zero_Trust.md) | RBAC·ABAC·ReBAC, OAuth/OIDC, NIST ZTA, Agent 위임·3단 제약 |
| 14 | [14. Logging과 Observability](01-network_security/14-Logging과_Observability.md) | Log·Metric·Trace, 감사 추적, OpenTelemetry, Agent 실행 추적 |

## Track 2. 시스템 아키텍처 · 분산 설계 (`02-system_architecture/`, 1편 완료 / 12편 계획)

| 번호 | 노트 | 다루는 핵심 내용 |
|---|---|---|
| 1 | [01. 시스템 아키텍처 설계](02-system_architecture/01-시스템_아키텍처_설계.md) | FR/NFR, 10대 품질 속성, C4 모델, AICC 추적성, 경영과학 모델 라우팅 |
