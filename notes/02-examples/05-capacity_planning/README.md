# 예제 05: AI Agent 추론 클러스터 용량 산정 (`05-capacity_planning`)

> **상위 목차:** [실전 의사결정 예제 목차](../README.md)

**예상 피크 트래픽과 순간 스파이크 상황에서 SLA(P95 지연 2.0초 이하, Headroom 가동률 70% 이하)를 만족하는 최소 비용 GPU 복제본(Replica) 수량을 산정하는 PM 의사결정 예제**입니다. 온톨로지로 워크로드·자원·SLA 제약을 선언하고, SHACL 검증 → SPARQL 추출 → 해석적 Erlang-C ($M/M/c$) 대기행렬 계산 + 고정 시드(`seed=42`) 몬테카를로 시뮬레이션을 수행합니다.

---

## 1. 시나리오 및 입력 파라미터

AI Agent 프로덕션 추론 클러스터의 운영 조건은 [ontology/abox.ttl](ontology/abox.ttl)에 정의되어 있습니다.

| 구분 | 항목 | 값 | 비고 |
|---|---|---:|---|
| **워크로드** | 평균 도착률 ($\lambda_{\text{avg}}$) | 18.0 req/s | 일중 평균 트래픽 |
| **워크로드** | 피크 배율 (PAR) | 2.5x | 피크 도착률 $\lambda_{\text{peak}} = 45.0$ req/s |
| **워크로드** | 순간 스파이크 배율 | 1.30x (15% 구간) | 스파이크 시 $\lambda_{\text{spike}} = 58.5$ req/s |
| **컴퓨팅 자원** | 단일 GPU 처리율 ($\mu$) | 6.0 req/s | 평균 서비스 시간 $1/\mu = 0.1667$ 초 |
| **컴퓨팅 자원** | GPU 복제본 월 단가 | \$2,200 / 월 | L40S 48GB 예약 인스턴스 기준 |
| **SLA 제약** | P95 총 지연시간 상한 | 2.00 초 이하 | 대기시간 + 추론 서비스 시간 합계 |
| **SLA 제약** | 최대 허용 가동률 ($\rho_{\max}$) | 70.0% 이하 | 장애·트래픽 급증 대비 Headroom 30% 확보 |

---

## 2. 온톨로지 및 파이프라인 구조

- **TBox ([ontology/tbox.ttl](ontology/tbox.ttl))**: `ComputeResource`, `WorkloadProfile`, `SLAConstraint`, `SizingCandidate` 클래스와 관계(`usesResource`, `evaluatesWorkload`, `subjectToSLA`) 정의
- **ABox ([ontology/abox.ttl](ontology/abox.ttl))**: $c \in \{8, 10, 12, 14\}$ GPU 복제본 후보와 단가·트래픽·SLA 인스턴스 선언
- **SHACL ([ontology/shapes.ttl](ontology/shapes.ttl))**: 양의 도착률·처리율·단가, $\text{PAR} \ge 1.0$, 가동률 상한 $(0, 1.0]$ 등 정합성 검증
- **SPARQL ([queries/01-extract_workload.rq](queries/01-extract_workload.rq))**: 후보별 복제본 수, 단가, 처리율, 워크로드 및 SLA 기준을 일괄 추출

피크 구간 트래픽 강도(Erlangs)와 가동률은 다음과 같이 정의됩니다.

$$
a = \frac{\lambda_{\text{peak}}}{\mu} = \frac{45.0}{6.0} = 7.5, \qquad \rho = \frac{a}{c} = \frac{7.5}{c}
$$

---

## 3. 실행 결과 및 대안 비교

[scripts/analyze.py](scripts/analyze.py) 실행 결과([outputs/report.json](outputs/report.json), `seed=42`, 24,000건 중 워밍업 4,000건 제외 20,000건 집계)는 아래와 같습니다.

| GPU 수량 ($c$) | 월간 비용 (USD) | 가동률 ($\rho$) | Erlang-C 대기확률 | 해석적 평균 대기 ($W_q$) | 해석적 총 지연 ($W$) | 시뮬레이션 P95 (초) | 시뮬레이션 P99 (초) | P95 SLA ($\le 2.0$ 초) | Headroom ($\le 70\%$) | 최종 판정 |
|---:|---:|---:|---:|---:|---:|---:|---:|:---:|:---:|:---:|
| **8** | \$17,600 | 93.75% | 80.73% | 0.2691 s | 0.4358 s | 2.1245 s | 2.6715 s | FAIL | FAIL | 불가 |
| **10** | \$22,000 | 75.00% | 30.66% | 0.0204 s | 0.1871 s | 0.5546 s | 0.8182 s | PASS | FAIL | 불가 |
| **12 (권장)** | **\$26,400** | **62.50%** | **9.58%** | **0.0035 s** | **0.1702 s** | **0.5102 s** | **0.7629 s** | **PASS** | **PASS** | **채택** |
| **14** | \$30,800 | 53.57% | 2.43% | 0.0006 s | 0.1673 s | 0.5056 s | 0.7591 s | PASS | PASS | 과잉 투자 |

### 복제본 수량별 시뮬레이션 P95 지연시간 추이

```mermaid
xychart-beta
    title "GPU Replicas vs Simulated P95 Latency (sec)"
    x-axis ["c=8", "c=10", "c=12 (Rec)", "c=14"]
    y-axis "P95 Latency (sec)" 0 --> 2.4
    bar [2.1245, 0.5546, 0.5102, 0.5056]
    line [2.0, 2.0, 2.0, 2.0]
```

### 복제본 수량별 월간 클러스터 비용 추이

```mermaid
xychart-beta
    title "GPU Replicas vs Monthly Cost (USD)"
    x-axis ["c=8", "c=10", "c=12 (Rec)", "c=14"]
    y-axis "Monthly Cost (USD)" 15000 --> 32000
    bar [17600, 22000, 26400, 30800]
```

---

## 4. PM 의사결정 요약

1. **권장안: 12 GPU 복제본 (\$26,400/월)**
   - 피크 가동률 62.50%(여유율 37.50%)로 Headroom 70% 기준을 충족하며, 1.30x 순간 스파이크(58.5 req/s)에서도 P95 지연시간 **0.5102초** (SLA 2.0초 대비 74.5% 여유), P99 지연시간 **0.7629초** 를 유지합니다.
2. **8 GPU (\$17,600/월) 기각 사유**
   - 해석적 평균 지연($W = 0.4358$ 초)만 보면 안전해 보이지만, 가동률 93.75% 상태에서 1.30x 스파이크가 유입되면 클러스터 최대 처리량(48 req/s)을 초과해 대기열이 급증하며 P95 지연이 **2.1245초** 로 SLA를 위반합니다.
3. **10 GPU (\$22,000/월) 기각 사유**
   - P95 지연시간(0.5546초)은 통과하지만 피크 가동률이 75.00%로 Headroom 70% 정책을 위반합니다. GPU 노드 1대 장애 시 가동률이 83.3%로 급등해 복원력이 부족합니다.
4. **14 GPU (\$30,800/월) 보류 사유**
   - 12 GPU 대비 월 **\$4,400** (연 \$52,800)을 추가 지출하지만 P95 지연시간 단축 효과는 **4.6 ms** (0.5102초 → 0.5056초)에 불과해 한계 효용이 매우 낮습니다.

---

## 5. 실행 및 테스트 방법

```bash
python3 scripts/analyze.py
pytest tests/test_example.py -v
```
