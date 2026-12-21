# Track 1. 네트워크 · 보안 아키텍처 (`01-network_security/`)

> [개념 노트 전체 목차](../README.md) · **다음:** [Track 2. 시스템 아키텍처 · 분산 설계](../02-system_architecture/README.md)
>
> IP·CIDR·Port·TCP/UDP·DNS·HTTP/TLS 같은 네트워크 기초부터 Routing·NAT·VPC·Firewall·Proxy/LB·Bastion/VPN·IAM/Zero Trust·Observability까지, AI 서비스와 Agentic AI의 신뢰 경계(Trust Boundary)를 설계하기 위한 14편입니다.

## 수록 노트

| 번호 | 노트 | 다루는 핵심 내용 |
|---|---|---|
| 1 | [01. IP 주소](01-IP_주소.md) | 공인 IP vs 사설 IP, 대역 분리, 식별자 vs 인증의 구분 |
| 2 | [02. Subnet과 CIDR](02-Subnet과_CIDR.md) | 서브넷 분할, CIDR 표기법(`/8`~`/32`), 방화벽 규칙·온톨로지 집합 비유 |
| 3 | [03. Port](03-Port.md) | IP와 Port 관계, 주요 포트(22·80·443·5432·6379·11434), Binding(`127.0.0.1` vs `0.0.0.0`) |
| 4 | [04. TCP와 UDP](04-TCP와_UDP.md) | 3-Way Handshake, 신뢰성 vs 지연시간 트레이드오프, AI Agent 음성/LLM 매핑, HTTP/3·QUIC |
| 5 | [05. DNS](05-DNS.md) | 계층 구조, 주요 레코드(A·CNAME·TXT 등), TTL, Public vs Private DNS 보안 |
| 6 | [06. HTTP와 TLS](06-HTTP와_TLS.md) | HTTP 요청·응답, 멱등성(Idempotency Key), 상태코드, TLS Handshake·Termination, mTLS |
| 7 | [07. Routing](07-Routing.md) | Routing Table, Longest Prefix Match, Public/Private/Isolated Subnet, 도달 가능성 그래프 |
| 8 | [08. NAT](08-NAT.md) | PAT/NAPT, SNAT vs DNAT, NAT Gateway 고정 Egress IP, Agent Egress 통제·DLP |
| 9 | [09. VPC](09-VPC.md) | 3단 AI Agent VPC 설계, Security Group(Stateful) vs NACL(Stateless), VPC 연결·Blast Radius |
| 10 | [10. Firewall](10-Firewall.md) | Inbound/Outbound, Stateful/Stateless, WAF vs 네트워크 방화벽, 온톨로지 정책 검증($R-P$, $P-R$, $O-P$) |
| 11 | [11. Proxy와 Load Balancer](11-Proxy와_Load_Balancer.md) | Forward/Reverse Proxy, L4 vs L7 LB, Health Check, AI Gateway·모델 라우팅·LLM 운영 지표 |
| 12 | [12. Bastion과 VPN](12-Bastion과_VPN.md) | Bastion vs VPN, Full/Split Tunnel, ZTNA·관리형 접근, AI Agent Execution Gateway |
| 13 | [13. IAM과 Zero Trust](13-IAM과_Zero_Trust.md) | RBAC·ABAC·ReBAC, OAuth 2.0·OIDC, Workload Identity, NIST ZTA, Agent 위임 구조·3단 제약 |
| 14 | [14. Logging과 Observability](14-Logging과_Observability.md) | Log·Metric·Trace 3대 축, 감사 추적, OpenTelemetry, AI Agent 분산 추적·$O-P$ 탐지 |
