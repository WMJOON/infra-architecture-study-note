---
title: 14. Logging과 Observability (관측성과 감사 추적)
track: Track 1 (네트워크 · 보안 아키텍처)
order: 14
parent: "../../../docs/01-학습_로드맵.md"
prev: "[13-IAM과 Zero Trust](13-IAM과_Zero_Trust.md)"
next: "[Track 2-01 시스템 아키텍처 설계](../02-system_architecture/01-시스템_아키텍처_설계.md)"
estimated_time: 30분
status: active
updated: 2026-12-21
tags: [학습자료, 인프라아키텍처, 보안, Logging, Observability, OpenTelemetry, DistributedTracing, AuditTrail, SLO, SLI]
---

# 14. Logging과 Observability (관측성과 감사 추적)

> **트랙:** Track 1 (네트워크 · 보안 아키텍처) · **소요 시간:** 약 30분 · **이전:** [13-IAM과 Zero Trust](13-IAM과_Zero_Trust.md) · **다음:** [Track 2-01 시스템 아키텍처 설계](../02-system_architecture/01-시스템_아키텍처_설계.md)

---

앞선 1장부터 13장까지가 시스템이 **어떻게 동작해야 하는가**를 설계하고 통제하는 과정이었다면, 14장은 시스템이 **실제로 그렇게 동작했는가**를 관측하고 검증하는 계층을 다룬다.

**Logging**은 시스템 내부에서 발생한 이산적 사건을 시계열 기록으로 남기는 행위이며, **Observability**(관측성)는 외부로 방출되는 텔레메트리(Log · Metric · Trace)만으로 시스템의 내부 상태를 추론하고 미지의 장애·정책 위반 원인을 규명할 수 있는 능력이다.

## 14.1 Monitoring과 Observability의 차이

전통적인 **Monitoring**은 사전에 예상한 실패 조건(예: CPU 90% 초과, HTTP 5xx 증가)을 감시하는 데 초점을 맞춘다. 반면 분산 마이크로서비스와 확률적 AI Agent가 결합된 환경에서는 사전에 예측하지 못한 복합 실패(Unknown Unknowns)가 빈번하게 발생한다.

| 구분 | Monitoring | Observability |
| :--- | :--- | :--- |
| 핵심 질문 | 시스템이 정상인가? | 왜 이런 결과가 발생했는가? |
| 대상 문제 | 알려진 실패 패턴 (Known Unknowns) | 예측하지 못한 복합 이상 (Unknown Unknowns) |
| 주요 수단 | 임계치 알람, 고정 대시보드 | 고카디널리티 로그, 분산 트레이스, 동적 질의 |
| AI 서비스 사례 | GPU 사용률 95% 알람 | 특정 테넌트·프롬프트에서 환각 및 Tool 재시도 폭증 원인 추적 |

Observability는 단순 장애 대응을 넘어, AI Agent의 실행 이력 분석·성능 평가·신뢰 보정(Trust Calibration)을 위한 필수 기반이다.

## 14.2 Observability의 3대 기둥 (3 Pillars)

관측성은 성격이 다른 세 가지 텔레메트리 신호인 **Log**, **Metric**, **Trace**를 상호 연계해 구성한다.

| 기둥 | 데이터 형태 | 핵심 역할 | 대표 활용 | 비용·저장 특성 |
| :--- | :--- | :--- | :--- | :--- |
| **Log** | 타임스탬프가 있는 이산 이벤트 레코드 | 특정 시점에 무엇이 일어났는지 상세 기록 | 오류 원인 분석, 보안 감사, 프롬프트·Tool 호출 기록 | 저장량 큼, 인덱싱·보존 정책 필수 |
| **Metric** | 시간 축 위의 수치 집계값 (Counter, Gauge, Histogram) | 전체 시스템의 추세·용량·성능을 저비용으로 파악 | RPS, TTFT p95, KV Cache 사용률, SLO 측정 | 압축 효율 높음, 장기 추세 분석에 적합 |
| **Trace** | 분산 요청의 종단 간 경로 (Span 트리) | 여러 서비스·모델·Tool을 거치는 단일 요청의 병목 추적 | AI Agent → AI Gateway → LLM → DB 지연 분해 | 요청 단위 샘플링 전략 필요 |

세 신호는 고립되어 있을 때보다 **상관 식별자**(Correlation ID: `trace_id`, `span_id`, `request_id`)로 연결될 때 진가를 발휘한다.

```mermaid
flowchart LR
    M["Metric<br/>이상 징후 탐지<br/>예: TTFT p95 급등"] -->|시간대·서비스 필터| T["Trace<br/>병목 구간 특정<br/>trace_id로 Span 추적"]
    T -->|span_id 연계| L["Log<br/>상세 원인 확인<br/>오류 메시지·Tool 입력값"]
    L -.->|새 지표 도출| M
```

1. **Metric**이 "지금 문제가 생겼다"는 신호를 포착한다.
2. **Trace**가 "어느 구간의 어느 호출에서 지연·오류가 발생했는가"를 좁힌다.
3. **Log**가 "그 순간 정확한 입력·정책 판단·예외 내용이 무엇이었는가"를 확정한다.

## 14.3 Structured Logging과 PII 마스킹

사람이 눈으로 읽기 위한 자유 형식 문자열 로그(`"User 1024 called refund API failed"`)는 대규모 분산 환경에서 자동 검색·집계·정책 검증에 취약하다. 운영 시스템에서는 키-값 스키마를 고정한 **Structured Logging**(구조화 로그, 주로 JSON)을 표준으로 삼는다.

```json
{
  "timestamp": "2026-12-21T04:12:33.418Z",
  "level": "WARN",
  "service": "agent-orchestrator",
  "trace_id": "4bf92f3577b34da6a3ce929d0e0e4736",
  "span_id": "00f067aa0ba902b7",
  "tenant_id": "brand_a",
  "principal_id": "cust_88412",
  "actor_id": "agent_cs_v2",
  "mandate_id": "mnd_20261221_0091",
  "action": "tool.order.refund",
  "decision": "DENY",
  "reason": "refund_window_exceeded",
  "latency_ms": 42
}
```

### AI 서비스에서의 PII 마스킹과 로그 거버넌스

AI Agent 서비스에서는 고객의 전화번호, 주민등록번호, 계좌번호, 주소가 자연어 프롬프트와 Tool 응답에 그대로 섞여 들어온다. 이를 원문 그대로 로그 저장소에 적재하면 로그 시스템 자체가 새로운 개인정보 유출 경로가 된다.

| 보호 단계 | 적용 기법 | 설명 |
| :--- | :--- | :--- |
| 수집 전 (Ingestion) | 정규식·NER 기반 PII 마스킹 | 전화번호·이메일·카드번호를 `[REDACTED_PHONE]` 등으로 치환 |
| 식별 필요 시 | 단방향 해싱 (Salted Hash) | 원문은 제거하되 동일 고객의 반복 오류 상관 분석은 유지 |
| 저장소 분리 | 메타데이터 로그 vs 페이로드 저장소 | 감사·운영 로그와 민감 프롬프트 원문의 접근 권한·보존 기간 분리 |
| 보존 주기 | TTL 및 자동 파기 | 법적 감사 로그(장기 보존)와 디버그 로그(단기 보존) 차등 관리 |

## 14.4 Distributed Tracing과 OpenTelemetry

단일 사용자 요청이 AI Agent 웹 진입점에서 시작해 AI Gateway, Agent Orchestrator, 내부 LLM 추론 서버, 외부 Tool API, PostgreSQL까지 수십 개의 홉(Hop)을 거치는 환경에서는 개별 서버 로그만으로는 전체 실행 흐름을 재구성할 수 없다.

**OpenTelemetry**(OTel)는 특정 벤더에 종속되지 않고 Log · Metric · Trace를 표준 형식으로 계측·수집·전송(OTLP)하는 사실상의 산업 표준이다. 각 서비스는 HTTP 헤더(`traceparent`)로 `trace_id`를 전파하고, 자신이 수행한 작업 구간을 **Span**으로 기록한다.

```mermaid
sequenceDiagram
    participant U as 사용자 / AI Agent
    participant GW as AI Gateway
    participant AG as Agent Orchestrator
    participant LLM as GPU LLM 서버
    participant TOOL as 주문 조회 Tool / DB

    Note over U,TOOL: 단일 trace_id = 4bf9...4736 전파
    U->>GW: Span 1: POST /chat (총 1,420ms)
    GW->>AG: Span 2: 인증·Rate Limit 통과 후 전달 (1,380ms)
    AG->>LLM: Span 3: 의도 분석 · Tool 선택 (TTFT 180ms, 총 420ms)
    LLM-->>AG: tool_call: get_order(order_id)
    AG->>TOOL: Span 4: PEP 정책 검증 및 DB 조회 (95ms)
    TOOL-->>AG: 주문 데이터 반환
    AG->>LLM: Span 5: 최종 답변 생성 (TTFT 210ms, 총 790ms)
    LLM-->>AG: 응답 토큰 스트림
    AG-->>GW: 응답 및 토큰 사용량 집계
    GW-->>U: 최종 응답 반환
```

AI 워크로드의 Span에는 일반 HTTP 속성(`http.method`, `http.status_code`) 외에 **GenAI 특화 속성**을 함께 기록해야 품질과 비용을 동시에 관측할 수 있다.

| 속성 범주 | 대표 Span 속성 예시 | 활용 목적 |
| :--- | :--- | :--- |
| 모델 실행 | `gen_ai.system`, `gen_ai.request.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens` | 모델별 비용 정산 및 Fallback 비율 분석 |
| 추론 지연 | `llm.ttft_ms`, `llm.tps`, `llm.queue_wait_ms` | GPU 병목과 네트워크 지연 분리 |
| Agent 실행 | `agent.step_index`, `agent.tool.name`, `agent.policy.decision` | 무한 루프 탐지, 정책 거부 사유 추적 |

## 14.5 Audit Trail과 Bastion · Agent 책임 추적성 (Accountability)

일반적인 애플리케이션 디버그 로그와 보안 **Audit Trail**(감사 추적 로그)은 목적과 요구사항이 다르다.

| 구분 | Application Log | Audit Log (Audit Trail) |
| :--- | :--- | :--- |
| 주요 목적 | 장애 디버깅, 성능 최적화 | 보안 사고 조사, 규정 준수, 법적 책임 입증 |
| 기록 대상 | 예외, 경고, 내부 상태 전이 | 인증, 권한 변경, 데이터 조회·변경, 관리 명령, Tool 실행 |
| 샘플링 허용 여부 | 고트래픽 시 샘플링 가능 | **불가** (100% 전수 기록 원칙) |
| 무결성 요구 | 일반 저장소 | **WORM**(Write-Once-Read-Many), 변조 방지·접근 격리 |

### Bastion과 Agent 위임 체인의 감사 연결

12장에서 다룬 Bastion의 핵심 존재 이유는 관리자의 접속·명령 실행을 단일 관문에서 빠짐없이 기록하는 데 있다. 마찬가지로 13장에서 정의한 Agentic AI 위임 모델에서는 모든 리소스 접근 Audit Log가 다음 추적 체인을 온전히 포함해야 한다.

```mermaid
flowchart LR
    P[Principal<br/>위임한 사용자] --> M[Mandate<br/>위임 범위·만료]
    M --> A[Actor<br/>실행한 AI Agent]
    A --> PEP[PEP Decision<br/>ALLOW / DENY]
    PEP --> R[Resource & Action<br/>호출 API·대상 데이터]
    R --> AL[(Immutable Audit Log<br/>trace_id + timestamp)]
```

Audit Log에 `Principal`, `Mandate`, `Actor`, `PEP Decision`, `Resource`가 함께 기록되어야만 사후 감사 시 "어떤 고객의 위임으로, 어떤 Agent가, 어떤 정책 판단을 거쳐, 어느 데이터에 접근했는가"를 입증할 수 있다.

## 14.6 Alerting과 SLO · SLI · Error Budget

수집한 텔레메트리가 실제 운영 안정성으로 이어지려면 측정 기준과 경보 체계를 명확히 정의해야 한다.

| 개념 | 정의 | AI 서비스 예시 |
| :--- | :--- | :--- |
| **SLI** (Service Level Indicator) | 서비스 품질을 측정하는 정량 지표 | 유효 응답 비율, TTFT 1.5초 이내 응답 비율, Tool 호출 성공률 |
| **SLO** (Service Level Objective) | SLI에 대해 내부적으로 설정한 목표치 | 월간 가용성 99.9%, TTFT p95 1.5초 이하 99% 달성 |
| **SLA** (Service Level Agreement) | 고객과 법적·계약적으로 약속한 최소 기준 | 월간 가용성 99.5% 미달 시 크레딧 보상 |
| **Error Budget** | SLO를 위반하지 않고 허용할 수 있는 실패 여유분 | 가용성 SLO 99.9%일 때 허용 오류 비율 0.1% (월 약 43.2분) |

오류 예산(Error Budget)은 다음과 같이 정의한다.

$$
\text{Error Budget} = 1 - \text{SLO}
$$

예를 들어 월간 가용성 SLO가 $0.999$ (99.9%)라면 Error Budget은 $0.001$ (0.1%)이다. Error Budget이 충분히 남아 있으면 신규 모델 배포나 실험을 빠르게 진행하고, 빠르게 소진(Burn Rate 급증)되면 기능 배포를 멈추고 안정화 작업에 집중한다.

### Alert Fatigue 방지 원칙

- **증상 기반 알람(Symptom-based Alerting):** CPU 80% 같은 내부 원인 지표로 새벽에 호출하지 않고, 오류율 상승·SLO Burn Rate 초과처럼 **사용자 경험에 직접 영향을 주는 증상**에 알람을 건다.
- **원인 지표는 대시보드에 배치:** GPU 메모리, Queue Depth, DB 커넥션 풀 같은 원인 지표는 알람을 받은 운영자가 원인을 진단할 때 여는 대시보드로 분리한다.
- **실행 가능성(Actionability):** 모든 알람에는 대응 런북(Runbook)과 명확한 담당자가 연결되어야 한다.

## 14.7 관측 기반 보안 정책 검증: $O - P$ 와 Track 1 통합 폐루프

10장(Firewall)에서 보안 정책 검증을 세 집합으로 모델링했다.

- $P$: 정책상 허용된 접근 (Permitted)
- $R$: 실제 도달 가능한 경로 (Reachable)
- $O$: 관측된 접근 행위 (Observed)

14장의 Logging과 Observability는 바로 **집합 $O$ 를 신뢰성 있게 수집하고 정제하는 계층**이다. VPC Flow Log, Firewall Log, AI Gateway Access Log, Bastion Session Log, PEP Audit Log를 통합하면 실제 발생한 모든 접근 행위 집합 $O$ 가 구성된다.

$$
O - P = \text{실제 관측되었으나 정책상 허용되지 않은 행위}
$$

```mermaid
flowchart TD
    D[설계 · 선언 계층<br/>Ontology · SHACL · 정책 P] --> E[집행 계층<br/>VPC · Firewall · Bastion · IAM · PEP]
    E -->|실제 트래픽·실행| O[관측 계층<br/>Flow Log · OTel Trace · Audit Log O]
    O --> V{정책 정합성 검증<br/>R - P 및 O - P 분석}
    V -->|O - P 공집합 아님| INC[침해 대응 · 즉시 차단<br/>우회 경로 제거]
    V -->|정책 누락·과잉 탐지| FB[정책·Mandate·방화벽 개정]
    INC --> D
    FB --> D
```

| 검증 항목 | 입력 신호 | 탐지 결과 | 후속 조치 |
| :--- | :--- | :--- | :--- |
| 네트워크 우회 탐지 | VPC Flow Log + Security Group 정책 | Bastion을 거치지 않은 SSH 연결($O - P$) | 방화벽 규칙 즉시 차단, 침해 조사 |
| Agent 권한 일탈 탐지 | PEP Audit Log + Mandate 정책 | 위임 범위 밖 Tool 호출 시도($O - P$) | Credential 철회, 프롬프트 인젝션 분석 |
| 미사용 과잉 권한 정리 | 90일 Audit Log($O$) vs IAM 정책($P$) | 허용되었으나 미사용인 과도한 권한($P - O$) | 최소 권한 원칙에 따른 권한 축소 |

이로써 Track 1의 네트워크·보안 아키텍처는 **선언($P$) → 집행(VPC·Firewall·Bastion·IAM) → 관측($O$) → 검증 및 환류($R - P$, $O - P$)** 로 이어지는 완전한 폐루프(Closed Loop)를 이룬다.

---

## [3축 지식 정리]

- **원리 (What):** Observability는 **Log(이산 사건) · Metric(수치 추세) · Trace(분산 경로)** 를 상관 식별자(`trace_id`)로 통합해 미지의 장애와 보안 이상을 규명하는 능력이며, **Audit Trail**은 변조 불가능한 전수 기록으로 사람과 AI Agent의 책임 추적성(Accountability)을 보장한다.
- **보는 법 (How):** Metric으로 SLO/Error Budget 이상을 감지하고, OpenTelemetry Trace로 AI Agent → AI Gateway → LLM → Tool 구간별 병목을 좁힌 뒤, PII가 마스킹된 Structured Log와 Audit Log(`Principal → Mandate → Actor → Resource`)로 정확한 원인과 정책 위반($O - P$)을 확정한다.
- **함정과 경계 (When / Limit):** 프롬프트·응답 원문을 마스킹 없이 로그에 적재하면 로그 저장소가 개인정보 유출 거점이 된다. 또한 Audit Log에 샘플링을 적용하거나 대상 서버와 동일한 권한으로 수정·삭제할 수 있게 두면 침해 시 흔적이 인멸되어 감사 기능이 무력화된다.
