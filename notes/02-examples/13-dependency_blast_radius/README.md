# 13. 서비스 의존성 그래프 및 장애 영향 범위(Blast Radius) 분석 (`13-dependency_blast_radius`)

> **상위 목차:** [실전 의사결정 예제](../README.md) · **온톨로지 활용 비중:** 높음 (Hard/Soft 의존성 형상 · SHACL 폴백 검증 · 역방향 BFS 장애 전파)

---

## 1. 비즈니스 질문과 관심사 분리

AI Agent 플랫폼(9개 서비스)에서 특정 마이크로서비스나 외부 API에 장애가 발생했을 때, **어느 서비스가 전체 플랫폼을 중단시키는 단일 장애점(SPOF)이며, 시간당 비즈니스 손실(`$/hr`)은 얼마인가?**

이 예제는 **서비스 의존성 형상(Topology)** 과 **매출·트래픽 영향 데이터(Data)** 를 분리한다.
- **`topology/` (RDF/OWL + SHACL):** 9개 서비스와 15개 의존 엣지(`HardDependency` 6개 vs `SoftDependency` 9개)만 선언한다. SHACL(`SoftDependencyFallbackShape`)은 모든 `SoftDependency`에 폴백/서킷브레이커 명세가 존재하도록 강제한다.
- **`data/service_revenue.csv`:** 고객 접점 서비스(`APIGateway`, `AgentOrchestrator`, `OrderAPI`)의 시간당 매출(`$/hr`)과 요청량을 별도 CSV로 관리한다.
- **`scripts/analyze.py` (SPARQL + 역방향 BFS):** SPARQL로 의존성 그래프를 추출한 뒤, 각 서비스 장애 시 **Hard Blast Radius**(직접·전이 하드 의존 서비스)와 **Degraded Radius**(서킷브레이커·폴백으로 격리된 성능 저하 서비스)를 분리 산출한다.

---

## 2. AI Agent 플랫폼 서비스 의존성 그래프

실선(`-->`)은 장애가 즉시 전파되는 **Hard Dependency**, 점선(`-.->`)은 서킷브레이커/폴백이 존재하는 **Soft Dependency**다.

```mermaid
flowchart LR
    GW["APIGateway<br>($2,000/hr)"]
    AG["AgentOrchestrator<br>($12,000/hr)"]
    ORD["OrderAPI<br>($18,000/hr)"]
    AUTH["AuthService<br>(tier-0)"]
    LLMGW["LLMGateway<br>(tier-1)"]
    EXTLLM["ExternalLLM<br>(tier-1)"]
    VDB["VectorDB<br>(tier-1)"]
    REDIS["RedisCache<br>(tier-2)"]
    AUDIT["AuditLogger<br>(tier-2)"]

    GW -->|"Hard"| AUTH
    AG -->|"Hard"| AUTH
    ORD -->|"Hard"| AUTH
    AG -->|"Hard"| LLMGW
    AG -->|"Hard"| VDB
    LLMGW -->|"Hard"| EXTLLM

    GW -.->|"Soft (Route CB)"| AG
    GW -.->|"Soft (Route CB)"| ORD
    GW -.->|"Soft (Buffer)"| AUDIT
    AG -.->|"Soft (Bypass)"| REDIS
    AG -.->|"Soft (DLQ)"| AUDIT
    ORD -.->|"Soft (DB Read)"| REDIS
    ORD -.->|"Soft (DLQ)"| AUDIT
    LLMGW -.->|"Soft (Bypass)"| REDIS
    LLMGW -.->|"Soft (Buffer)"| AUDIT

    style AUTH fill:#ffe6e6,stroke:#cc0000,stroke-width:2px
    style EXTLLM fill:#fff0e6,stroke:#cc5500,stroke-width:2px
    style REDIS fill:#e6f7ff,stroke:#0077cc,stroke-width:1px
    style AUDIT fill:#e6f7ff,stroke:#0077cc,stroke-width:1px
```

---

## 3. SPOF 장애 영향 범위 및 시간당 손실 분석 (`outputs/report.json`)

> 실행 명령: `python3 scripts/analyze.py` · 회귀 테스트: `pytest --import-mode=importlib tests/test_example.py` (**5 passed**) · SHACL: **PASS**

플랫폼 전체 시간당 매출은 **`$32,000/hr`** (총 `85,000 req/hr`)이다.

| 장애 발생 서비스 (SPOF) | Tier | 직접 매출 | Hard 의존 서비스 (전이 포함) | **Hard 장애 손실 (`$/hr`)** | Degraded 서비스 (폴백 격리) | Degraded 노출 (`$/hr`) |
|---|---|---:|---|---:|---|---:|
| **`AuthService`** | `tier-0` | `$0` | `APIGateway`, `AgentOrchestrator`, `OrderAPI` (3) | **`$32,000/hr`** | 없음 (0) | `$0/hr` |
| **`OrderAPI`** | `tier-1` | `$18,000` | 자체 중단 (0) | **`$18,000/hr`** | `APIGateway` (1) | `$2,000/hr` |
| **`ExternalLLM`** | `tier-1` | `$0` | `LLMGateway`, `AgentOrchestrator` (2) | **`$12,000/hr`** | `APIGateway` (1) | `$2,000/hr` |
| **`LLMGateway`** | `tier-1` | `$0` | `AgentOrchestrator` (1) | **`$12,000/hr`** | `APIGateway` (1) | `$2,000/hr` |
| **`VectorDB`** | `tier-1` | `$0` | `AgentOrchestrator` (1) | **`$12,000/hr`** | `APIGateway` (1) | `$2,000/hr` |
| **`AgentOrchestrator`** | `tier-1` | `$12,000` | 자체 중단 (0) | **`$12,000/hr`** | `APIGateway` (1) | `$2,000/hr` |
| **`APIGateway`** | `tier-0` | `$2,000` | 자체 중단 (0) | **`$2,000/hr`** | 없음 (0) | `$0/hr` |
| **`RedisCache`** | `tier-2` | `$0` | 없음 (0) | **`$0/hr`** | `APIGateway`, `AgentOrchestrator`, `LLMGateway`, `OrderAPI` (4) | `$32,000/hr` |
| **`AuditLogger`** | `tier-2` | `$0` | 없음 (0) | **`$0/hr`** | `APIGateway`, `AgentOrchestrator`, `LLMGateway`, `OrderAPI` (4) | `$32,000/hr` |

```mermaid
xychart-beta
    title "서비스별 단일 장애(SPOF) 시 Hard 장애 손실 (USD/hr)"
    x-axis ["AuthService", "OrderAPI", "ExternalLLM", "LLMGateway", "VectorDB", "AgentOrch", "APIGateway", "RedisCache", "AuditLogger"]
    y-axis "시간당 Hard 손실 (USD/hr)" 0 --> 35000
    bar [32000, 18000, 12000, 12000, 12000, 12000, 2000, 0, 0]
```

### PM · 아키텍처 핵심 인사이트

1. **숨은 최상위 SPOF는 `AuthService` (`$32,000/hr`):** 직접 매출은 `$0`이지만 모든 고객 접점 서비스가 하드 의존하므로, Multi-Region Active-Active 및 로컬 토큰 검증 캐시 도입이 1순위 투자 대상이다.
2. **전이 장애(`ExternalLLM -> LLMGateway -> AgentOrchestrator`):** `ExternalLLM` 장애는 2홉 전파로 `$12,000/hr` 손실을 유발하지만, `APIGateway`의 라우트 서킷브레이커 덕분에 `OrderAPI`(`$18,000/hr`)는 무중단 유지된다. `LLMGateway`에 멀티 모델 폴백을 추가해 `ExternalLLM` 엣지를 `SoftDependency`로 전환하면 `$12,000/hr` 리스크를 제거할 수 있다.
3. **Soft 격리 효과 (`RedisCache`, `AuditLogger`):** 의존 서비스가 4개에 달하지만 모든 엣지가 폴백을 갖춘 `SoftDependency`이므로 Hard 중단 손실은 **`$0/hr`** 로 억제된다.

---

## 4. 온톨로지 적용 vs 단순 CSV/Python 비교

| 관점 | 온톨로지 (RDF/OWL + SHACL) + 그래프 탐색 | 단순 CSV + Python 스크립트 |
|---|---|---|
| **유리한 상황** | 서비스·의존성 유형(`Hard` vs `Soft`)·폴백 근거를 **네트워크 도달성(09편)·가용성 투자(14편)** 와 공통 형상 그래프로 공유하고, CI에서 폴백 미기재·순환 의존을 자동 차단할 때 | 서비스가 5개 미만이고 1회성 장애 시나리오만 표로 정리할 때 |
| **장점** | SHACL로 자기참조(Self-dependency) 및 폴백 미문서화 `SoftDependency`를 계산 전에 차단하고, 매출 CSV만 갱신해도 동일 형상에서 SPOF 순위를 즉시 재계산 가능 | 의존성 엣지 리스트 CSV만으로 빠르게 그래프를 그릴 수 있음 |
| **주의점** | 실제 런타임 호출 그래프(OpenTelemetry 트레이스 등)와 `abox.ttl`의 동기화 파이프라인이 필요함 | Soft/Hard 구분 기준이나 폴백 근거가 주석으로만 남아 시간이 지나면 거짓 안전(False Resilience)이 누적되기 쉬움 |

---

## 5. 실행 및 테스트 방법

```bash
python3 scripts/analyze.py
pytest --import-mode=importlib tests/test_example.py -v
```
