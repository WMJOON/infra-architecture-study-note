---
title: 11. Proxy와 Load Balancer
track: Track 1 (네트워크 · 보안 아키텍처)
order: 11
parent: "../../../docs/01-학습_로드맵.md"
prev: "[10-Firewall](10-Firewall.md)"
next: "[12-Bastion과 VPN](12-Bastion과_VPN.md)"
estimated_time: 25분
status: active
updated: 2026-12-21
tags: [학습자료, 인프라아키텍처, 네트워크, Proxy, ReverseProxy, LoadBalancer, APIGateway, AIGateway, HealthCheck]
---

# 11. Proxy와 Load Balancer

> **트랙:** Track 1 (네트워크 · 보안 아키텍처) · **소요 시간:** 약 25분 · **이전:** [10-Firewall](10-Firewall.md) · **다음:** [12-Bastion과 VPN](12-Bastion과_VPN.md)

---

**Proxy**(프록시)는 클라이언트와 서버 사이에서 통신을 중계하는 시스템이고, **Load Balancer**(로드 밸런서)는 여러 서버에 요청을 분산하는 시스템이다.

- **Proxy:** 누구를 대신하여 통신할 것인가?
- **Load Balancer:** 어느 서버에서 요청을 처리할 것인가?

## 11.1 Forward Proxy

**Forward Proxy**는 클라이언트를 대신해 외부 서버에 요청을 전달한다.

```mermaid
flowchart LR
    A[사용자 A] --> P[Forward Proxy]
    B[사용자 B] --> P
    P --> C[외부 API]
    P --> D[외부 웹사이트]
```

외부 서버는 일반적으로 클라이언트가 아니라 Proxy와 직접 통신하게 된다. 대표적인 용도는 다음과 같다.

- 외부 웹사이트 접근 통제
- 외부 API 호출 관리
- 요청 및 응답 기록
- 콘텐츠 필터링
- 캐싱

예를 들어 여러 AI Agent의 외부 API 호출을 Forward Proxy로 집중시키면, 접근 가능한 외부 서비스를 통제하고 사용량을 일괄 기록할 수 있다. 다만 HTTPS 요청 본문을 검사하려면 별도의 TLS 처리 구조가 필요하다.

## 11.2 Reverse Proxy

**Reverse Proxy**는 반대로 서버를 대신해 외부 요청을 수신한다. 사용자는 실제 내부 서버의 주소를 알 필요 없이 Reverse Proxy의 주소로 접속한다. Nginx가 대표적인 Reverse Proxy 소프트웨어다.

```mermaid
flowchart LR
    A[사용자] --> P[Reverse Proxy]
    P --> B[웹 서버]
    P --> C[API 서버]
    P --> D[AI 서버]
```

대표적인 용도는 다음과 같다.

- 내부 서버 주소 및 구성 추상화
- TLS Termination
- URL 기반 요청 분기
- 캐싱 및 압축
- 요청량 제한(Rate Limiting)
- 인증 시스템 연계

**URL 기반 요청 분기 예시**

| 사용자 요청 | 전달 대상 |
| :--- | :--- |
| `example.com/` | Frontend |
| `example.com/api/` | Backend |
| `example.com/chat/` | Agent 서버 |
| `example.com/admin/` | 관리자 서버 |

서로 다른 백엔드 시스템을 운영하더라도 사용자에게는 하나의 통합 서비스처럼 제공할 수 있다.

## 11.3 Forward Proxy와 Reverse Proxy 비교

| 구분 | Forward Proxy | Reverse Proxy |
| :--- | :--- | :--- |
| 대리 대상 | 클라이언트 | 서버 |
| 대표적인 위치 | 외부 통신 출구 | 서비스 진입점 |
| 주요 목적 | 요청 통제 | 요청 수신 및 전달 |
| AI 활용 사례 | Agent의 외부 API 호출 통제 | AI 서비스의 통합 진입점 |

## 11.4 Load Balancer

**Load Balancer**는 들어오는 요청을 여러 서버에 적절히 분산하는 장치다. 하나의 AI 서버가 모든 요청을 처리하면 사용자가 증가할 때 응답 시간이 급격히 길어지거나 장애가 발생한다. Load Balancer를 사용하면 여러 서버로 부하를 분산하고, 장애가 발생한 서버를 자동으로 요청 대상에서 제외할 수 있다.

```mermaid
flowchart LR
    A[사용자 요청] --> L[Load Balancer]
    L --> B[AI 서버 1]
    L --> C[AI 서버 2]
    L --> D[AI 서버 3]
```

**Scale Up과 Scale Out**

| 구분 | Scale Up | Scale Out |
| :--- | :--- | :--- |
| 확장 방식 | 개별 서버 성능 향상 | 서버 수 증가 |
| 예시 | GPU 메모리 증설 | GPU 서버 3대 운영 |
| 주요 한계 | 개별 장비의 성능 한계 | 분산 시스템 관리 복잡도 |
| Load Balancer | 필수는 아님 | 일반적으로 활용 |

## 11.5 Load Balancing 알고리즘

| 알고리즘 | 작동 방식 |
| :--- | :--- |
| Round Robin | 서버에 순차적으로 요청 할당 |
| Weighted Round Robin | 서버별 가중치에 따라 요청 할당 |
| Least Connections | 활성 연결이 적은 서버에 할당 |
| Least Response Time | 응답 시간 등을 고려해 서버 선택 |
| Consistent Hashing | 특정 키를 기준으로 서버 매핑 |

예를 들어 GPU 서버 세 대의 상대 처리 역량이 각각 1, 2, 6이고 동일한 처리 비용을 가진 총 90건의 요청을 분산한다고 가정한다.

| 서버 | 상대 처리 역량 | Round Robin | Weighted 방식 |
| :--- | :--- | :--- | :--- |
| 서버 A | 1 | 30건 | 10건 |
| 서버 B | 2 | 30건 | 20건 |
| 서버 C | 6 | 30건 | 60건 |

**Round Robin 분산 결과**

```text
서버 A  ██████████            30건
서버 B  ██████████            30건
서버 C  ██████████            30건
```

**Weighted Round Robin 분산 결과**

```text
서버 A  ███                   10건
서버 B  ███████               20건
서버 C  ████████████████████  60건
```

AI 추론에서는 요청별로 입력 토큰, 출력 토큰, 컨텍스트 길이가 크게 다르므로 단순한 요청 건수만으로 부하를 판단하면 서버 간 불균형이 발생할 수 있다.

## 11.6 Health Check

Load Balancer는 각 서버가 정상적으로 요청을 처리할 수 있는지 주기적으로 확인한다. 이를 **Health Check**라고 한다.

```mermaid
flowchart LR
    A[Load Balancer] --> B[서버 A - 정상]
    A --> C[서버 B - 정상]
    A -.-> D[서버 C - 장애]
    D --> E[요청 대상 제외]
```

예를 들어 일정 간격으로 상태 확인 엔드포인트를 호출한다.

```http
GET /health
```

```json
{
  "status": "healthy"
}
```

AI 서버에서는 프로세스가 실행 중이라는 사실과 실제 추론 요청을 처리할 준비가 되었다는 사실을 구분해야 한다.

| 검사 유형 | 확인 대상 |
| :--- | :--- |
| Liveness | 프로세스가 살아 있는가? |
| Readiness | 새로운 요청을 처리할 준비가 되었는가? |
| Startup | 초기화 및 모델 로딩이 완료되었는가? |

대형 모델이 아직 GPU 메모리에 로딩 중인 서버로 추론 요청이 유입되지 않도록 **Readiness** 상태를 분리해 활용해야 한다.

## 11.7 L4와 L7 Load Balancer

네트워크 계층에 따라 Load Balancer는 L4와 L7으로 구분한다.

| 구분 | L4 Load Balancer | L7 Load Balancer |
| :--- | :--- | :--- |
| 동작 계층 | 전송 계층 (TCP / UDP) | 애플리케이션 계층 (HTTP 등) |
| 판단 기준 | IP, Port, Protocol | HTTP Host, Path, Header 등 |
| 대표 용도 | TCP 연결 분산 | 웹 및 API 요청 분기 |
| 처리 복잡도 | 상대적으로 낮음 | 상대적으로 높음 |

L4는 연결 중심으로 분산하고, L7은 HTTP 경로·헤더 같은 애플리케이션 정보를 활용해 세밀하게 분기할 수 있다.

```mermaid
flowchart LR
    A[Client] --> B[L7 Load Balancer]
    B -->|/chat| C[LLM 서버]
    B -->|/embedding| D[Embedding 서버]
    B -->|/rerank| E[Reranker 서버]
```

이러한 L7 분기 구성은 하나의 AI 서비스에서 여러 종류의 모델을 함께 운영할 때 유용하다.

## 11.8 Reverse Proxy와 API Gateway

**API Gateway**는 Reverse Proxy의 요청 중계 기능에 API 관리 정책을 결합한 시스템이다.

| 기능 | Reverse Proxy | Load Balancer | API Gateway |
| :--- | :--- | :--- | :--- |
| 요청 중계 | O | 구현에 따라 | O |
| 서버 부하 분산 | 지원 가능 | 핵심 기능 | 지원 가능 |
| TLS 처리 | 지원 가능 | 지원 가능 | 지원 가능 |
| API 인증 | 지원 가능 | 제품에 따라 | 주요 기능 |
| API 사용량 제한 | 지원 가능 | 제품에 따라 | 주요 기능 |
| API 버전 관리 | 구성에 따라 | 구성에 따라 | 주요 기능 |
| API별 사용량 추적 | 구성에 따라 | 구성에 따라 | 주요 기능 |

이 세 개념은 상호 배타적인 제품 분류가 아니다. Nginx 같은 단일 소프트웨어가 Reverse Proxy와 Load Balancer의 역할을 동시에 수행할 수 있다.

## 11.9 AI Gateway 설계 사례

멀티 모델 AI 시스템에 적용하는 **AI Gateway**의 전형적인 아키텍처는 다음과 같다.

```mermaid
flowchart TD
    A[사용자 / Agent] --> B[AI Gateway]
    B --> C[인증 및 권한 확인]
    C --> D[Rate Limit / Budget]
    D --> E[Model Router]
    E --> F[외부 LLM API]
    E --> G[GPU Load Balancer]
    E --> H[Embedding API]
    G --> I[GPU 서버 A]
    G --> J[GPU 서버 B]
    G --> K[GPU 서버 C]
    F --> L[응답 및 사용량 기록]
    I --> L
    J --> L
    K --> L
    H --> L
```

AI Gateway는 일반 API Gateway보다 많은 제어 요소를 포함한다.

- **Model Routing:** 작업 특성에 적합한 모델 선택
- **Token Rate Limiting:** 요청 횟수가 아닌 토큰 기준 사용량 제한
- **Budget Control:** 사용자 및 업무별 비용 통제
- **Fallback:** 장애 발생 시 허용된 대체 모델로 자동 전환
- **Observability:** 응답 시간, 토큰 사용량, 실패율 기록
- **Data Governance:** 외부 모델에 전달할 수 있는 데이터 통제

**Model Routing과 Load Balancing의 차이**

| 구분 | Model Routing | Load Balancing |
| :--- | :--- | :--- |
| 핵심 질문 | 어떤 모델이 적합한가? | 어느 서버가 처리하는 것이 적합한가? |
| 판단 기준 | 비용, 품질, 업무 특성 | 처리 부하, 연결 수, 대기 시간 |
| 예시 | Gemma 또는 Qwen 선택 | Qwen 서버 A 또는 B 선택 |
| 목적 | 업무 적합성 최적화 | 처리 자원 배분 최적화 |

두 문제는 개념적으로 구분되지만, 실제 운영에서는 모델 가용성이나 서버 대기열이 모델 선택에도 영향을 미치므로 함께 최적화한다.

## 11.10 AI 서비스 운영에서의 주요 지표

| 지표 | 의미 |
| :--- | :--- |
| RPS | 초당 요청 수 (Requests Per Second) |
| Concurrency | 동시 처리 요청 수 |
| Queue Depth | 대기 중인 요청 수 |
| Latency | 요청부터 응답까지의 전체 지연 시간 |
| TTFT | 첫 번째 토큰 생성까지 걸린 시간 (Time To First Token) |
| TPS | 초당 토큰 처리량 (Tokens Per Second) |
| Error Rate | 요청 실패 비율 |
| GPU Utilization | GPU 연산 사용률 |
| KV Cache Usage | 추론용 KV 캐시 메모리 사용량 |

LLM 추론에서는 단순 연결 수뿐 아니라 대기열(Queue Depth), 토큰 처리량(TPS), KV Cache 사용량을 함께 관측해야 자원 배분을 정확하게 수행할 수 있다.

## 11.11 아키텍처와 자원 배분 관점의 핵심

| 개념 | 해결하는 문제 |
| :--- | :--- |
| Forward Proxy | 외부로 나가는 통신 관리 |
| Reverse Proxy | 내부 서비스의 통합 진입점 |
| Load Balancer | 서버 간 처리 자원 배분 |
| API Gateway | API 접근 및 사용 정책 관리 |
| AI Gateway | 모델 선택, 비용 및 AI 사용 정책 관리 |

경제학적 관점에서 보면 Load Balancer와 AI Gateway는 한정된 연산 자원을 수요와 우선순위에 따라 배분하는 **자원 배분**(Resource Allocation) 메커니즘이다.

---

## [3축 지식 정리]

- **원리 (What):** Proxy는 클라이언트(Forward) 또는 서버(Reverse)를 대리해 통신을 중계·통제하며, Load Balancer는 L4/L7 수준에서 다수의 서버로 부하를 분산한다. AI Gateway는 여기에 모델 라우팅·토큰 제한·비용 통제·폴백을 결합한 통합 제어 계층이다.
- **보는 법 (How):** AI 서버 분산에서는 단순 요청 수가 아니라 **TTFT · TPS · Queue Depth · KV Cache Usage**를 기준으로 부하를 보고, 프로세스 생존(Liveness)과 모델 로딩 완료(Readiness/Startup)를 분리해 Health Check를 설계한다.
- **함정과 경계 (When / Limit):** LLM 요청은 컨텍스트 길이에 따라 연산 비용이 수십 배 차이 나므로 단순 Round Robin은 특정 GPU 서버의 KV Cache 고갈을 초래한다. 또한 모델 선택(Model Routing)과 인스턴스 분산(Load Balancing)의 책임을 섞으면 장애 폴백과 비용 통제 정책이 불투명해진다.
