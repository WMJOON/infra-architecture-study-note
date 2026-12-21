# Track 2. 시스템 아키텍처 · 분산 설계 (`02-system_architecture/`)

> [개념 노트 전체 목차](../README.md) · **이전:** [Track 1. 네트워크 · 보안 아키텍처](../01-network_security/README.md)
>
> 요구사항과 품질 속성 트레이드오프에서 출발해 분산 시스템, 데이터 저장·캐시·큐, 이벤트 기반·MSA, 컨테이너/쿠버네티스, 복원력, 용량 계획, 경영과학 기반 자원 최적화까지 다루는 12편 응용 트랙입니다.

## 수록 노트

| 번호 | 노트 | 다루는 핵심 내용 |
|---|---|---|
| 1 | [01. 시스템 아키텍처 설계](01-시스템_아키텍처_설계.md) | FR/NFR, 10대 품질 속성, C4 모델, AI Agent 요구사항 추적성, 경영과학 모델 라우팅 |
| 2 | [02. 분산 시스템](02-분산_시스템.md) | 부분 장애, 분산 컴퓨팅 8대 오류, 논리적 시계·순서, 멱등성, 합의(Raft/Paxos), Agent 분산 상태 |
| 3 | [03. CAP 정리와 일관성](03-CAP_정리와_일관성.md) | CAP · PACELC, CP vs AP, 일관성 모델(Linearizability~Eventual), AI 서비스 정합성 설계 |
| 4 | [04. 데이터베이스 아키텍처](04-데이터베이스_아키텍처.md) | OLTP vs OLAP, B-Tree vs LSM-Tree, 복제·샤딩, Polyglot Persistence(RDB·Vector·Graph) |
| 5 | [05. 캐시 아키텍처](05-캐시_아키텍처.md) | Cache-Aside/Write-Through/Back, LRU/LFU, Stampede, Prompt·Semantic Cache vs KV Cache |
| 6 | [06. 메시지 큐](06-메시지_큐.md) | Queue vs Pub/Sub, 전달 보장·Idempotent Consumer, DLQ, Backpressure, LLM 비동기 파이프라인 |
| 7 | [07. 이벤트 기반 아키텍처](07-이벤트_기반_아키텍처.md) | Event Notification/Sourcing/CQRS, Saga · Outbox 패턴, Agent 감사·Work Memory 스트림 |
| 8 | [08. 마이크로서비스](08-마이크로서비스.md) | 모놀리스 vs MSA, Bounded Context, 동기/비동기 통신, 장애 전파, AI 서비스 분리 기준 |
| 9 | [09. 컨테이너와 쿠버네티스](09-컨테이너와_쿠버네티스.md) | VM vs Container, Pod·Deployment·Service·Ingress, GPU 스케줄링, HPA/KEDA, NetworkPolicy |
| 10 | [10. 복원력 엔지니어링](10-복원력_엔지니어링.md) | Timeout·Retry(Jitter)·Circuit Breaker·Bulkhead·Fallback, LLM 폴백, Chaos Engineering |
| 11 | [11. 용량 계획](11-용량_계획.md) | Little's Law, 피크·Headroom, GPU/KV Cache 사이징, 배치-지연시간 곡선, 부하 테스트 |
| 12 | [12. 경영과학과 자원 최적화](12-경영과학과_자원_최적화.md) | LP·MILP·대기행렬(M/M/c), AI 모델 라우팅 비용 최소화 수리 모델, 3대 자매 저장소 통합 관점 |
