# 01. Network Traffic Cost — 네트워크 형상 온톨로지와 행렬 기반 운영 비용 산출

> **상위 목차:** [실전 의사결정 예제](../README.md) · **관련 본문:** [Track 1-08 NAT](../../01-concepts/01-network_security/08-NAT.md) · [Track 1-09 VPC](../../01-concepts/01-network_security/09-VPC.md) · **온톨로지 활용 비중:** 중간 (형상 선언 + 행렬 변환)

---

## 1. 비즈니스 질문과 관심사 분리

AI Agent 서비스가 월 **1,000만 건**의 요청을 처리할 때, 네트워크 구성(NAT Gateway · Cross-AZ · VPC Private Endpoint · 자체 호스팅)에 따라 **월간 네트워크 트래픽 비용이 얼마나 달라지는가?**

이 예제는 **형상(Topology)과 운영 데이터(Data)를 엄격히 분리**한다.
- **`topology/` (RDF/OWL + SHACL):** 순수 네트워크 형상(Node · Zone/AZ · Path · 통과 과금 구간 · `BillingResource` 인스턴스)만 선언한다. 전송량과 단가는 RDF에 넣지 않는다.
- **`data/` (CSV · YAML):** 시간에 따라 변하는 월간 트래픽(`traffic.csv`), 버전·적용기간이 붙은 가격표(`pricing.csv`), 수요 배수 시나리오(`scenarios.yaml`)를 정형 데이터로 관리한다.
- **`scripts/analyze.py` (SPARQL + NumPy):** 형상 그래프에서 추출한 경로-구간 관계를 **Path-Link Matrix $H$** 로 변환하고 벡터·행렬 연산으로 비용을 계산한다.

```mermaid
flowchart LR
    A["네트워크 형상<br>topology/*.ttl (RDF/OWL)"] --> B["SHACL 구조 검증"]
    B --> C["SPARQL 추출<br>(경로 · 과금 리소스)"]
    C --> D["Path-Link Matrix H<br>& 리소스 목록"]
    E["data/traffic.csv<br>data/pricing.csv<br>data/scenarios.yaml"] --> F["NumPy 수치 엔진<br>v = H^T d, C = p^T v + F"]
    D --> F
    F --> G["시나리오별 비용 비교<br>(outputs/report.json)"]
```

---

## 2. 네트워크 형상과 Path-Link Matrix $H$

### ① Baseline vs 개선 형상 구조

```mermaid
flowchart LR
    subgraph Base["Baseline: Multi-AZ NAT GW (2대) + Cross-AZ"]
        A1["AI Agent (AZ-A)"] --> N1["NAT GW (AZ-A/B)"] --> L1["External LLM"]
        A1 -->|"Cross-AZ"| V1["Vector DB (AZ-B)"]
        A1 --> N1 --> C1["External CRM"]
    end
    subgraph OptB["Option B: Private Endpoint (4 ENI) + Same-AZ"]
        A2["AI Agent (AZ-A)"] --> E1["VPC Endpoint (LLM)"] --> L2["External LLM"]
        A2 -->|"Same-AZ (무료)"| V2["Vector DB (AZ-A)"]
        A2 --> E2["VPC Endpoint (CRM)"] --> C2["External CRM"]
    end
```

### ② Baseline의 Path-Link Matrix $H$

하나의 통신 경로가 **복수의 과금 구간**을 동시에 거칠 수 있다. 예를 들어 Baseline에서 `Agent → External LLM`은 **NAT 처리비**와 **인터넷 송신비(Internet Egress)** 를 모두 발생시킨다.

| 통신 경로 ($d$, 기준 1.0x) | `NAT_DATA` | `INTERNET_EGRESS` | `CROSS_AZ` | `VPC_ENDPOINT` |
|---|---:|---:|---:|---:|
| `path_llm` (`30,000 GB`) | 1 | 1 | 0 | 0 |
| `path_vectordb` (`50,000 GB`) | 0 | 0 | 1 | 0 |
| `path_crm` (`20,000 GB`) | 1 | 1 | 0 | 0 |

### ③ 벡터 · 행렬 비용 계산 공식

$$
v = H^{\top} d, \qquad C = p^{\top} H^{\top} d + F
$$

- $d$: 경로별 월간 전송량 벡터 (`data/traffic.csv`, `[30000, 50000, 20000]` GB)
- $H$: SPARQL로 추출한 Path-Link Matrix (경로 × 과금 구간)
- $v = H^{\top} d$: 각 과금 구간별 총 처리량(GB) 벡터
- $p$: 과금 구간별 단가 벡터 (`data/pricing.csv`, `[0.045, 0.090, 0.010, 0.010]` USD/GB)
- $F$: 아키텍처에 배치된 모든 **`BillingResource` 인스턴스별** 월간 고정비 합계 (예: NAT Gateway 2대 = `2 × 720h × $0.045 = $64.80`)

*(실제 클라우드 과금에서는 방향별 요금, 계단식 구간 단가, 무료 티어를 가격 테이블 로직에 추가 확장할 수 있다.)*

---

## 3. 실행 결과 (`outputs/report.json`)

> 실행 명령: `python3 scripts/analyze.py` · 회귀 테스트: `pytest --import-mode=importlib tests/test_example.py` (**4 passed**) · SHACL: **PASS**

### ① 기준 수요 (1.0x · 10M req/mo) 비용 비교

| 아키텍처 형상 | 고정비 리소스 인스턴스 | 월 변동비 | 월 고정비 ($F$) | 월 총비용 ($C$) | 연 총비용 | Baseline 대비 절감 |
|---|---|---:|---:|---:|---:|---:|
| **Baseline: NAT GW (2 AZ) + Cross-AZ** | NAT GW 2대 (`AZ-A/B`) | `$7,250.00` | `$64.80` | **`$7,314.80`** | `$87,777.60` | 기준 |
| **Option B: Private Endpoint + Same-AZ** | VPCE ENI 4개 (`LLM·CRM × 2 AZ`) | `$500.00` | `$28.80` | **`$528.80`** | `$6,345.60` | **`-92.77%` (`-$6,786/월`)** |
| **Option C: Self-Hosted LLM + CRM VPCE** | VPCE ENI 2개 (`CRM × 2 AZ`) | `$200.00` | `$14.40` | **`$214.40`** | `$2,572.80` | **`-97.07%` (`-$7,100/월`)** |

### ② 수요 변동 시나리오 비교 (`data/scenarios.yaml` — 온톨로지 수정 없이 재계산)

| 아키텍처 형상 | 저수요 (`0.5x`) | 기준 수요 (`1.0x`) | 고수요 (`2.0x`) |
|---|---:|---:|---:|
| **Baseline (NAT + Cross-AZ)** | `$3,689.80/월` | `$7,314.80/월` | `$14,564.80/월` |
| **Option B (Private Endpoint + Same-AZ)** | `$278.80/월` | `$528.80/월` | `$1,028.80/월` |
| **Option C (Self-Hosted LLM + CRM VPCE)** | `$114.40/월` | `$214.40/월` | `$414.40/월` |

```mermaid
xychart-beta
    title "기준 수요(1.0x) 아키텍처별 월간 네트워크 비용 (USD)"
    x-axis ["Baseline (NAT+CrossAZ)", "Option B (VPCE+SameAZ)", "Option C (SelfHost+VPCE)"]
    y-axis "월 비용 (USD)" 0 --> 8000
    bar [7314.8, 528.8, 214.4]
```

---

## 4. PM 의사결정 요약과 온톨로지 적용 트레이드오프

### ① PM 의사결정 포인트
- **가장 빠른 ROI는 Option B:** NAT Gateway와 Internet Egress 이중 과금(`$0.135/GB`)을 Private Endpoint(`$0.010/GB`)로 전환하고 Vector DB를 Same-AZ로 배치하는 것만으로 네트워크 비용의 **92.8%** (연 `$81,432`)를 절감한다.
- **Option C는 컴퓨트 비용과 합산 판단:** 네트워크 비용은 최저(`$214/월`)지만 자체 GPU 고정비가 추가되므로 [03-gpu_vs_external_api](../03-gpu_vs_external_api/README.md)의 손익분기점과 함께 판단해야 한다.

### ② 온톨로지를 적용했을 때 vs 단순 CSV/Python만 썼을 때

| 관점 | 온톨로지 형상 + 행렬 연산 | 단순 CSV + Python 스크립트 |
|---|---|---|
| **유리한 상황** | 아키텍처 버전·노드·AZ·과금 리소스가 수십 개 이상이고, **보안 도달성(09편)·장애 영향(13편)과 같은 형상 그래프를 재사용**할 때 | 경로가 3~5개뿐인 1회성 비용 추정 스프레드시트 |
| **장점** | SHACL로 누락된 AZ·잘못된 리소스 참조를 계산 전에 차단, 수요 변화 시 형상 TTL 재작성 불필요 | 초기 구축 속도가 가장 빠르고 학습 곡선이 낮음 |
| **주의점** | 소규모 일회성 계산에 과도한 TBox 설계를 넣으면 유지비만 늘어남 | 구조 변경 시 코드·표 간 불일치(누락된 NAT 인스턴스 등)가 조용히 발생하기 쉬움 |
