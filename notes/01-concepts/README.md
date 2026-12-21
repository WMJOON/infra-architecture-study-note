# 개념 노트 전체 목차 (`notes/01-concepts/`)

> **상위 목차:** [README.md](../../README.md) · [학습 로드맵](../../docs/01-학습_로드맵.md)
>
> **구성:** `Track 1` 네트워크 · 보안 아키텍처 **14편 완료** + `Track 2` 시스템 아키텍처 · 분산 설계 **12편 완료** + `Track 3` 보안 · 개인정보 · AI 거버넌스 **12편 완료** (총 **38편** 완료)

---

## Track 1. 네트워크 · 보안 아키텍처 (`01-network_security/`, 14편)

| 번호 | 노트 | 다루는 핵심 내용 |
|---|---|---|
| 1 | [01. IP 주소](01-network_security/01-IP_주소.md) | 공인 IP vs 사설 IP, 대역 분리, 식별자 vs 인증 |
| 2 | [02. Subnet과 CIDR](01-network_security/02-Subnet과_CIDR.md) | 서브넷 분할, CIDR 계산, 보안 정책 집합 표현 |
| 3 | [03. Port](01-network_security/03-Port.md) | 주요 포트 번호, Binding(`127.0.0.1` vs `0.0.0.0`), 방화벽 연동 |
| 4 | [04. TCP와 UDP](01-network_security/04-TCP와_UDP.md) | 3-Way Handshake, 신뢰성 vs 지연시간, AI Agent 워크로드 매핑 |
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

## Track 2. 시스템 아키텍처 · 분산 설계 (`02-system_architecture/`, 12편)

| 번호 | 노트 | 다루는 핵심 내용 |
|---|---|---|
| 1 | [01. 시스템 아키텍처 설계](02-system_architecture/01-시스템_아키텍처_설계.md) | FR/NFR, 10대 품질 속성, C4 모델, AI Agent 추적성, 경영과학 모델 라우팅 |
| 2 | [02. 분산 시스템](02-system_architecture/02-분산_시스템.md) | 부분 장애, 분산 컴퓨팅 8대 오류, 멱등성, 합의(Raft/Paxos), Agent 분산 상태 |
| 3 | [03. CAP 정리와 일관성](02-system_architecture/03-CAP_정리와_일관성.md) | CAP·PACELC, CP vs AP, 일관성 모델, AI 서비스·벡터DB 정합성 |
| 4 | [04. 데이터베이스 아키텍처](02-system_architecture/04-데이터베이스_아키텍처.md) | OLTP/OLAP, B-Tree/LSM-Tree, 복제·샤딩, Polyglot Persistence |
| 5 | [05. 캐시 아키텍처](02-system_architecture/05-캐시_아키텍처.md) | Cache-Aside/Write-Through/Back, Stampede, Prompt·Semantic Cache |
| 6 | [06. 메시지 큐](02-system_architecture/06-메시지_큐.md) | Queue vs Pub/Sub, 전달 보장, DLQ, Backpressure, LLM 비동기 파이프라인 |
| 7 | [07. 이벤트 기반 아키텍처](02-system_architecture/07-이벤트_기반_아키텍처.md) | Event Sourcing·CQRS, Saga·Outbox 패턴, Agent 감사 이벤트 스트림 |
| 8 | [08. 마이크로서비스](02-system_architecture/08-마이크로서비스.md) | 모놀리스 vs MSA, Bounded Context, 장애 전파, AI 서비스 분리 기준 |
| 9 | [09. 컨테이너와 쿠버네티스](02-system_architecture/09-컨테이너와_쿠버네티스.md) | Pod·Deployment·Service·Ingress, GPU 스케줄링, HPA/KEDA, NetworkPolicy |
| 10 | [10. 복원력 엔지니어링](02-system_architecture/10-복원력_엔지니어링.md) | Timeout·Retry·Circuit Breaker·Bulkhead·Fallback, Chaos Engineering |
| 11 | [11. 용량 계획](02-system_architecture/11-용량_계획.md) | Little's Law, 피크·Headroom, GPU/KV Cache 사이징, 부하 테스트 |
| 12 | [12. 경영과학과 자원 최적화](02-system_architecture/12-경영과학과_자원_최적화.md) | LP·MILP·M/M/c 대기행렬, AI 모델 라우팅 수리 최적화 |

## Track 3. 보안 · 개인정보 · AI 거버넌스 (`03-security_governance/`, 12편)

> AI PM · Product Designer 관점에서 **법률·표준 → 위험 → 통제 → 제품 요구사항 → 검증 → 증빙** 추적성을 정리한 통제 영역(Control Domain) 중심 이론 노트입니다. ([Track 3 안내](03-security_governance/README.md))

| 번호 | 노트 | 다루는 핵심 내용 |
|---|---|---|
| 1 | [01. 보안과 거버넌스 기초](03-security_governance/01-보안과_거버넌스_기초.md) | 법률·인증·국제표준·프레임워크·정책 5계층 구분, ISO 27001/42001·NIST·OWASP·PIPA·GDPR 지도 |
| 2 | [02. 위험 관리](03-security_governance/02-위험_관리.md) | ISO 23894·NIST AI RMF·EU AI Act 위험 등급, 정성·정량 평가, 위험 대응 4전략과 잔여 위험 승인 |
| 3 | [03. 식별과 접근 관리](03-security_governance/03-식별과_접근_관리.md) | 최소 권한·MFA·권한 이력 3년 보관(안전성 확보조치 기준), AI Agent 위임·Excessive Agency 통제 |
| 4 | [04. 네트워크 보안 거버넌스](03-security_governance/04-네트워크_보안_거버넌스.md) | 망분리·마이크로세그멘테이션·Zero Trust PEP/PDP, Agent Egress Allowlist·SSRF 방어 |
| 5 | [05. 데이터 분류와 보호](03-security_governance/05-데이터_분류와_보호.md) | 4단계 데이터 분류, 수집~파기 수명주기, 저장·전송 암호화·KMS/BYOK, 마스킹·가명·익명처리 |
| 6 | [06. Privacy by Design](03-security_governance/06-Privacy_by_Design.md) | PbD 7원칙 UX·PRD 매핑, 법적 근거·최소 수집·정보주체 권리(자동화 결정 거부)·국외이전·DPIA |
| 7 | [07. 애플리케이션과 API 보안](03-security_governance/07-애플리케이션과_API_보안.md) | OWASP ASVS·API Top 10·LLM Top 10, 입출력 검증·Rate Limiting·PRD 단계 위협 모델링 |
| 8 | [08. 클라우드와 테넌트 보안](03-security_governance/08-클라우드와_테넌트_보안.md) | 공동 책임 모델(IaaS~AI API), Silo/Bridge/Pool 격리, Vector DB·Semantic Cache·KMS 테넌트 분리 |
| 9 | [09. AI와 Agent 보안 거버넌스](03-security_governance/09-AI와_Agent_보안_거버넌스.md) | L0~L3 자율성 경계, ISO 42001·OWASP Agentic AI Top 10, HITL 승인·Kill Switch·Mandate 통제 |
| 10 | [10. 감사와 책임성](03-security_governance/10-감사와_책임성.md) | WHO·WHAT·WHEN·WHY·ON_BEHALF_OF 감사 추적, WORM 무결성, 접속기록 보관 및 월 1회 점검 |
| 11 | [11. 제3자와 공급망 위험](03-security_governance/11-제3자와_공급망_위험.md) | 외부 LLM·MCP 제공자 ZDR/No-Training·DPA·재위탁, 모델 변경·벤더 종속·Shadow AI 통제 |
| 12 | [12. 사고 대응과 업무 연속성](03-security_governance/12-사고_대응과_업무_연속성.md) | NIST CSF 탐지·대응·복구, AI 사고 롤백, GDPR·PIPA 72시간 유출 통지, RTO/RPO·Post-Mortem |
