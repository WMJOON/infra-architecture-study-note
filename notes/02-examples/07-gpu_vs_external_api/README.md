# 07. GPU vs External LLM API — 추론 인프라 손익분기점(BEP) 및 05↔07 네트워크 통합 분석

> **상위 목차:** [실전 의사결정 예제](../README.md) · **연계 예제:** [05-network_traffic_cost](../05-network_traffic_cost/README.md) · **온톨로지 활용 비중:** 낮음~중간 (대안 구조 선언 + 수치 BEP 모델)

---

## 1. 비즈니스 질문과 관심사 분리

**AI Agent 서비스**의 추론 인프라를 외부 LLM API(변동비 중심)로 유지할지, 자체 GPU 클러스터(4x H100 80GB, 계단형 고정비 중심)로 전환할지 결정하기 위해 **(a) 순수 컴퓨트 BEP**와 **(b) 예제 05의 네트워크 트래픽 비용(NAT · Private Endpoint · 자체 호스팅)을 합산한 통합 BEP**를 함께 분석합니다.

- **`topology/` (RDF/OWL + SHACL):** `InfrastructureOption → ComputeResource / PricingPlan / Workload` 의 순수 구조와 조인 키만 선언합니다.
- **`data/` (CSV · YAML):** API 토큰 단가, GPU 리스·MLOps 고정비, 처리량, 가동률 시나리오, 그리고 **예제 05의 네트워크 비용**(`pricing.csv`, `scenarios.yaml`)을 외부 데이터로 관리합니다.
- **`scripts/analyze.py` (SPARQL + NumPy):** 컴퓨트 단독 BEP, 가동률(40%·60%·80%) 민감도, 그리고 **05↔07 네트워크+컴퓨트 통합 BEP**를 일괄 계산합니다.

| 항목 | External LLM API | Self-Hosted GPU Cluster (4x H100) |
|---|---|---|
| 워크로드 기준 | 요청당 평균 2,000 토큰 (입력 1,500 + 출력 500) | 동일 |
| 월간 컴퓨트 고정비 | `$0.00` | 클러스터당 `$10,080` (GPU 리스) + `$4,920` (MLOps 고정) = 기본 **`$15,000.00/월`** |
| 요청당 컴퓨트 변동비 | **`$0.0030/req`** (입력 `$1.00/1M` + 출력 `$3.00/1M`) | **`$0.0002/req`** (전력·보조 로깅) |
| 1클러스터 유효 처리량 | 무제한 (관리형 탄력 확장) | 40% 시 4.8M / 60% 시 7.2M / 80% 시 9.6M 요청/월 (100% 이론 12M) |
| 예제 05 네트워크 비용 (10M 기준) | NAT Baseline `$7,314.80/월` / Private Endpoint `$528.80/월` | 자체 호스팅 + CRM VPCE `$214.40/월` |

---

## 2. 월간 요청량별 총비용 곡선 (컴퓨트 단독 · 기준 가동률 60%)

```mermaid
xychart-beta
    title "월간 요청량별 추론 인프라 총비용 비교 (USD/month, GPU 60% 가동률)"
    x-axis ["0.5M", "1M", "2M", "3M", "5M", "6M", "7M", "8M", "10M", "15M", "20M"]
    y-axis "월간 총비용 (USD)" 0 --> 65000
    line [1500, 3000, 6000, 9000, 15000, 18000, 21000, 24000, 30000, 45000, 60000]
    line [15100, 15200, 15400, 15600, 16000, 16200, 16400, 26680, 27080, 38160, 39160]
```

> 첫 번째 선은 **External LLM API**(선형 증가), 두 번째 선은 **Self-Hosted GPU Cluster**(계단형 증가)입니다. 5.36M 요청에서 1차 교차가 발생하며, 7.2M 초과 시 2번째 클러스터 증설 계단(8M 구간)을 거쳐 10M 이상에서 GPU가 우위를 확보합니다.

---

## 3. 토폴로지 · 데이터 · 손익분기점 수식

| 파일 | 역할 |
|---|---|
| [`topology/tbox.ttl`](topology/tbox.ttl) | `InfrastructureOption`, `ComputeResource`, `PricingPlan`, `Workload` 순수 구조 및 조인 키 정의 |
| [`topology/abox.ttl`](topology/abox.ttl) | External API vs Self-Hosted GPU 대안 구조 선언 |
| [`topology/shapes.ttl`](topology/shapes.ttl) | 대안-리소스-요금제-워크로드 참조 무결성 및 조인 키 SHACL 검증 |
| [`data/pricing.csv`](data/pricing.csv) | 컴퓨트 단가·고정비·처리량 및 **예제 05 네트워크 고정비/변동비** |
| [`data/scenarios.yaml`](data/scenarios.yaml) | 워크로드 토큰 수, 0.5M~20M 수요 구간, 가동률(40/60/80%), 05↔07 통합 시나리오 |
| [`queries/01-extract_options.rq`](queries/01-extract_options.rq) | 비교 대안별 구조 키 추출 SPARQL 질의 |
| [`scripts/analyze.py`](scripts/analyze.py) | SHACL 검증 → SPARQL 추출 → 컴퓨트 단독 BEP 및 05↔07 통합 BEP 계산 → `outputs/report.json` |
| [`tests/test_example.py`](tests/test_example.py) | SHACL, 컴퓨트 BEP, 계단형 증설 절벽, 05↔07 통합 BEP 불변식 회귀 검증 |

### 통합 손익분기점(BEP) 수식

$k$ 개 GPU 클러스터 고정비 $F_{\text{GPU}}^{(k)} = k \cdot F_{\text{lease}} + F_{\text{MLOps}} + F_{\text{net,GPU}}$ 와 API 측 네트워크 고정비 $F_{\text{net,API}}$, 그리고 요청당 총 변동비 $v_{\text{API}} + v_{\text{net,API}}$, $v_{\text{GPU}} + v_{\text{net,GPU}}$ 를 반영한 손익분기 요청량은 다음과 같습니다.

$$
Q_{\text{BEP}}^{(k)} = \frac{F_{\text{GPU}}^{(k)} - F_{\text{net,API}}}{(v_{\text{API}} + v_{\text{net,API}}) - (v_{\text{GPU}} + v_{\text{net,GPU}})}
$$

---

## 4. 실행 결과 (`outputs/report.json` 기준)

> 실행 명령: `python3 scripts/analyze.py` · 회귀 테스트: `pytest --import-mode=importlib tests/test_example.py` (**3 passed**) · SHACL: **PASS**

### ① 05↔07 네트워크 + 컴퓨트 통합 BEP 비교 (핵심)

| 비교 시나리오 | API 네트워크 (10M 기준) | GPU 네트워크 (10M 기준) | 1클러스터 BEP (요청/월) | 컴퓨트 단독 대비 변화 | 40% 가동률 실제 BEP | 10M(60% 가동률) 월 GPU 절감액 |
|---|---:|---:|---:|---:|---:|---:|
| **Compute-Only (네트워크 제외)** | `$0.00` | `$0.00` | **5,357,143 req** (10.71B tok) | 기준 | 8,957,143 req (2C) | `+$2,920.00/월` |
| **API (NAT Baseline) vs GPU (Self-Hosted)** | `$7,314.80` | `$214.40` | **4,265,222 req** (8.53B tok) | **`-20.38%` (`-1.09M req`)** | **4,265,222 req (1C)** | **`+$10,020.40/월`** |
| **API (Private Endpoint) vs GPU (Self-Hosted)** | `$528.80` | `$214.40` | **5,295,266 req** (10.59B tok) | **`-1.16%` (`-62K req`)** | 8,857,103 req (2C) | **`+$3,234.40/월`** |

### ② 컴퓨트 단독 수요 구간별 월간 비용 비교 (기준 GPU 가동률 60%)

| 월간 요청량 | 월간 토큰량 (B) | External API (USD/월) | Self-Hosted GPU (USD/월) | 필요 클러스터 수 | GPU 전환 시 월 절감액 (USD) | 권장 대안 |
|---:|---:|---:|---:|---:|---:|---|
| 0.5M | 1.0 | 1,500.00 | 15,100.00 | 1 | -13,600.00 | External API |
| 1.0M | 2.0 | 3,000.00 | 15,200.00 | 1 | -12,200.00 | External API |
| 3.0M | 6.0 | 9,000.00 | 15,600.00 | 1 | -6,600.00 | External API |
| 5.0M | 10.0 | 15,000.00 | 16,000.00 | 1 | -1,000.00 | External API |
| **6.0M** | **12.0** | **18,000.00** | **16,200.00** | **1** | **+1,800.00** | **Self-Hosted GPU** |
| **7.0M** | **14.0** | **21,000.00** | **16,400.00** | **1** | **+4,600.00** | **Self-Hosted GPU** |
| 8.0M | 16.0 | 24,000.00 | 26,680.00 | 2 | -2,680.00 | External API (증설 절벽) |
| **10.0M** | **20.0** | **30,000.00** | **27,080.00** | **2** | **+2,920.00** | **Self-Hosted GPU** |
| **20.0M** | **40.0** | **60,000.00** | **39,160.00** | **3** | **+20,840.00** | **Self-Hosted GPU** |

### ③ GPU 가동률 민감도 분석 (컴퓨트 단독)

| 평균 GPU 가동률 | 클러스터당 유효 처리량 | 최소 BEP 클러스터 수 | 실제 최소 BEP (요청/월) | 실제 최소 BEP (토큰/월) | 10M 요청 시 월 절감액 (GPU vs API) |
|---:|---:|---:|---:|---:|---:|
| **40%** (피크 편중) | 4,800,000 req | 2 | **8,957,143 req/mo** | **17.914B tok/mo** | **`-$7,160.00/월`** (3클러스터, API 유리) |
| **60%** (기준 운영) | 7,200,000 req | 1 | **5,357,143 req/mo** | **10.714B tok/mo** | **`+$2,920.00/월`** (2클러스터, GPU 유리) |
| **80%** (배치·최적화) | 9,600,000 req | 1 | **5,357,143 req/mo** | **10.714B tok/mo** | **`+$2,920.00/월`** (9M 구간까지 1클러스터 유지) |

---

## 5. Build vs Buy 의사결정 가이드와 온톨로지 적용 트레이드오프

### ① PM 의사결정 포인트

1. **네트워크를 최적화하지 않은 채 Build vs Buy를 판단하면 왜곡된다**: NAT Gateway + Internet Egress 상태(예제 05 Baseline)에서 외부 API를 쓰면 숨겨진 네트워크 변동비(`$0.000725/req`) 때문에 GPU 손익분기점이 5.36M에서 **4.27M 요청/월(-20.4%)** 로 크게 앞당겨집니다. 그러나 먼저 **Private Endpoint(예제 05 Option B)** 로 전환하면 네트워크 격차가 사라져 통합 BEP가 **5.30M 요청/월** 로 복원되므로, 섣불리 GPU 클러스터를 구축하기 전에 네트워크 경로 최적화부터 수행해야 합니다.
2. **가동률이 40% 이하로 떨어지면 컴퓨트 BEP가 67% 급등**: 평균 가동률 40%에서는 1클러스터 유효 용량(4.8M)이 컴퓨트 BEP(5.36M)에 못 미쳐 실제 BEP가 **8.96M 요청/월** 로 밀립니다. 자체 GPU 전환 전 연속 배칭(Continuous Batching)으로 평균 가동률 **60% 이상** 을 확보해야 합니다.
3. **계단형 증설 절벽(7.2M ~ 9.0M 구간)의 해법은 Hybrid Bursting**: 60% 가동률 기준 8M 요청에서는 2번째 클러스터를 통째로 증설하면 오히려 외부 API보다 월 `$2,680` 비쌉니다. 기저 7.2M은 자체 GPU 1클러스터로, 초과 0.8M만 외부 API로 버스팅하면 월 **`$18,840`** 으로 양쪽 순수 전략을 모두 하회합니다.

### ② 온톨로지 적용 vs 단순 CSV/Python 비교

| 관점 | 온톨로지 구조 + 외부 CSV/YAML | 단순 CSV + Python 스크립트 |
|---|---|---|
| **유리한 상황** | 리전·GPU SKU·네트워크 토폴로지(예제 05)·예약 할인 플랜 조합이 다수 존재해 **대안 구성의 참조 정합성을 강제**해야 할 때 | 2개 대안(API vs 단일 GPU 클러스터)의 1회성 BEP 산정 |
| **장점** | 리소스·요금제·워크로드 결합 규칙을 SHACL로 검증하고, 가격/네트워크 변동은 `data/pricing.csv` 수정만으로 즉시 재계산 | 대안이 2개뿐일 때 엑셀·단일 파이썬 스크립트가 훨씬 가볍고 빠름 |
| **주의점** | 이 예제처럼 대안 수가 적을 때는 온톨로지 비중을 낮추고 **수치 엔진(NumPy)과 크로스 예제 데이터 연계(05↔07)** 에 집중하는 것이 실용적 | 네트워크 비용이나 MLOps 고정비 항목이 누락되어 잘못된 BEP를 산출할 위험이 있음 |
