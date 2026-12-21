# 09. Capacity Planning — AI Agent 추론 클러스터 용량 산정 ($M/M/c$ + 몬테카를로)

> **상위 목차:** [실전 의사결정 예제](../README.md) · **온톨로지 활용 비중:** 낮음 (평가 구조 선언 + 대기행렬/시뮬레이션 엔진)

---

## 1. 비즈니스 질문과 관심사 분리

예상 피크 트래픽과 순간 스파이크 상황에서 **SLA(P95 지연 2.0초 이하, Headroom 가동률 70% 이하)를 만족하는 최소 비용 GPU 복제본(Replica) 수량**을 산정합니다.

- **`topology/` (RDF/OWL + SHACL):** `SizingCandidate → ComputeResource / WorkloadProfile / SLAConstraint` 의 순수 평가 구조와 조인 키만 선언합니다. 도착률·처리율·SLA 임계치·복제본 수·단가는 TTL에 넣지 않습니다.
- **`data/` (YAML · CSV):** 트래픽 도착률·PAR·스파이크·단일 GPU 처리율·SLA 임계치(`workload.yaml`)와 복제본 후보 목록(`candidates.csv`)을 정형 데이터로 관리합니다.
- **`scripts/analyze.py` (SPARQL + NumPy):** SPARQL로 평가 구조를 추출하고 외부 데이터를 조인한 뒤, 해석적 Erlang-C ($M/M/c$) 대기행렬 계산과 고정 시드(`seed=42`) 몬테카를로 스파이크 시뮬레이션을 수행합니다.

| 구분 | 항목 | 값 | 출처 파일 |
|---|---|---:|---|
| **워크로드** | 평균 도착률 ($\lambda_{\text{avg}}$) | 18.0 req/s | `data/workload.yaml` |
| **워크로드** | 피크 배율 (PAR) | 2.5x ($\lambda_{\text{peak}} = 45.0$ req/s) | `data/workload.yaml` |
| **워크로드** | 순간 스파이크 배율 | 1.30x (15% 구간, $\lambda_{\text{spike}} = 58.5$ req/s) | `data/workload.yaml` |
| **컴퓨팅 자원** | 단일 GPU 처리율 ($\mu$) | 6.0 req/s (평균 서비스 0.1667초) | `data/workload.yaml` |
| **컴퓨팅 자원** | GPU 복제본 월 단가 | `$2,200` / 월 (L40S 48GB) | `data/workload.yaml` |
| **SLA 제약** | P95 총 지연시간 상한 | 2.00초 이하 | `data/workload.yaml` |
| **SLA 제약** | 최대 허용 가동률 ($\rho_{\max}$) | 70.0% 이하 (Headroom 30%) | `data/workload.yaml` |

---

## 2. 토폴로지 · 데이터 · 대기행렬 수식

| 파일 | 역할 |
|---|---|
| [`topology/tbox.ttl`](topology/tbox.ttl) | `ComputeResource`, `WorkloadProfile`, `SLAConstraint`, `SizingCandidate` 순수 구조 및 조인 키 정의 |
| [`topology/abox.ttl`](topology/abox.ttl) | 4개 사이징 후보(`c=8, 10, 12, 14`)와 리소스·워크로드·SLA 연결 선언 |
| [`topology/shapes.ttl`](topology/shapes.ttl) | 후보별 리소스·워크로드·SLA 참조 무결성과 필수 조인 키 SHACL 검증 |
| [`data/workload.yaml`](data/workload.yaml) | 도착률, PAR, 스파이크 배율·확률, 단일 GPU 처리율·단가, SLA 임계치 |
| [`data/candidates.csv`](data/candidates.csv) | 후보 키별 GPU 복제본 수(`8, 10, 12, 14`) |
| [`queries/01-extract_workload.rq`](queries/01-extract_workload.rq) | 후보별 조인 키를 추출하는 SPARQL 질의 |
| [`scripts/analyze.py`](scripts/analyze.py) | SHACL 검증 → SPARQL 추출 → Erlang-C + 몬테카를로 시뮬레이션 → `outputs/report.json` |
| [`tests/test_example.py`](tests/test_example.py) | SHACL, 가동률·P95 단조 감소, SLA 권장안(`c=12`) 회귀 검증 |

피크 구간 트래픽 강도(Erlangs)와 가동률은 다음과 같이 정의됩니다.

$$
a = \frac{\lambda_{\text{peak}}}{\mu} = \frac{45.0}{6.0} = 7.5, \qquad \rho = \frac{a}{c} = \frac{7.5}{c}
$$

---

## 3. 실행 결과 (`outputs/report.json` 기준)

> 실행 명령: `python3 scripts/analyze.py` · 회귀 테스트: `pytest --import-mode=importlib tests/test_example.py` (**2 passed**) · SHACL: **PASS** · 시뮬레이션: `seed=42` (24,000건 중 워밍업 4,000건 제외 20,000건 집계)

| GPU 수량 ($c$) | 월간 비용 (USD) | 가동률 ($\rho$) | Erlang-C 대기확률 | 해석적 평균 대기 ($W_q$) | 해석적 총 지연 ($W$) | 시뮬레이션 P95 (초) | 시뮬레이션 P99 (초) | P95 SLA ($\le 2.0$ 초) | Headroom ($\le 70\%$) | 최종 판정 |
|---:|---:|---:|---:|---:|---:|---:|---:|:---:|:---:|:---:|
| **8** | `$17,600` | 93.75% | 80.73% | 0.2691 s | 0.4358 s | 2.1245 s | 2.6715 s | FAIL | FAIL | 불가 |
| **10** | `$22,000` | 75.00% | 30.66% | 0.0204 s | 0.1871 s | 0.5546 s | 0.8182 s | PASS | FAIL | 불가 |
| **12 (권장)** | **`$26,400`** | **62.50%** | **9.58%** | **0.0035 s** | **0.1702 s** | **0.5102 s** | **0.7629 s** | **PASS** | **PASS** | **채택** |
| **14** | `$30,800` | 53.57% | 2.43% | 0.0006 s | 0.1673 s | 0.5056 s | 0.7591 s | PASS | PASS | 과잉 투자 |

```mermaid
xychart-beta
    title "GPU Replicas vs Simulated P95 Latency (sec)"
    x-axis ["c=8", "c=10", "c=12 (Rec)", "c=14"]
    y-axis "P95 Latency (sec)" 0 --> 2.4
    bar [2.1245, 0.5546, 0.5102, 0.5056]
    line [2.0, 2.0, 2.0, 2.0]
```

---

## 4. PM 의사결정 요약과 온톨로지 적용 트레이드오프

### ① PM 의사결정 포인트

1. **권장안: 12 GPU 복제본 (`$26,400/월`)** — 피크 가동률 62.50%(여유율 37.50%)로 Headroom 70% 기준을 충족하며, 1.30x 순간 스파이크(58.5 req/s)에서도 P95 지연시간 **0.5102초**(SLA 2.0초 대비 74.5% 여유), P99 **0.7629초** 를 유지합니다.
2. **8 GPU (`$17,600/월`) 기각** — 평균 지연($W = 0.4358$ 초)만 보면 안전해 보이지만, 가동률 93.75% 상태에서 1.30x 스파이크가 유입되면 최대 처리량(48 req/s)을 초과해 P95가 **2.1245초** 로 SLA를 위반합니다.
3. **10 GPU (`$22,000/월`) 기각** — P95(0.5546초)는 통과하지만 피크 가동률 75.00%로 Headroom 정책 위반(노드 1대 장애 시 가동률 83.3% 급등).
4. **14 GPU (`$30,800/월`) 보류** — 12 GPU 대비 월 **`$4,400`** 추가 지출하지만 P95 단축 효과는 **4.6 ms** 에 불과합니다.

### ② 온톨로지 적용 vs 단순 CSV/Python 비교

| 관점 | 온톨로지 구조 + 외부 YAML/CSV | 단순 CSV + Python 스크립트 |
|---|---|---|
| **유리한 상황** | 다중 서비스·다중 리전·다중 SLA 티어별로 후보 조합과 정책 매핑을 **공통 카탈로그에서 검증**해야 할 때 | 단일 서비스의 피크 RPS 기반 GPU 수량 산정 |
| **장점** | 후보별 리소스·워크로드·SLA 연결 누락을 SHACL로 사전 차단하고, 트래픽 시나리오는 `data/workload.yaml`만 교체해 재시뮬레이션 | 대기행렬($M/M/c$)·몬테카를로 모델 자체는 순수 수치 계산이므로 Python/YAML만으로 매우 간결하게 구현 가능 |
| **주의점** | 이 문제의 본질은 **확률적 대기행렬 모델링**이므로, 온톨로지는 얇은 구조 메타데이터 층으로만 유지하는 것이 적절함 | 후보별 적용 SLA 기준이나 리소스 단가가 코드 여기저기 흩어지면 정책 감사 추적이 어려워짐 |
