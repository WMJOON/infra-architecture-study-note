# Example 01: AI Agent 네트워크 아키텍처별 월간 트래픽 비용 비교

> **상위 목차:** [실전 의사결정 예제](../README.md) · [학습 노트 목차](../../README.md)

월간 1,000만 요청(10M requests/month)을 처리하는 **AI Agent 서비스**에서 네트워크 구성(NAT Gateway · Cross-AZ · VPC Private Endpoint · 프라이빗 자체 LLM)을 온톨로지(OWL/RDF · SHACL · SPARQL)로 모델링하고, 아키텍처 대안별 월간 데이터 전송 비용과 절감 효과를 정량 비교합니다.

---

## 1. 비즈니스 의사결정 문제

AI Agent 서비스는 단순 텍스트 질의를 넘어 RAG 문서 청크 조회(Vector DB), 외부 LLM API 호출, 외부 CRM/ERP 도구 연동, 스트리밍 응답 전송 등 대용량 데이터 흐름을 수반합니다. 클라우드 환경에서 네트워크 경로를 무심코 기본값(NAT Gateway + Multi-AZ 분산)으로 두면 **숨겨진 데이터 전송비(Hidden Egress & NAT Tax)** 가 인프라 비용의 상당 부분을 잠식합니다.

본 예제는 동일한 1,000만 월간 요청(총 115,000 GB/월 데이터 이동)을 처리하는 3가지 아키텍처를 비교합니다.

| 대안 | 구성 요약 | 핵심 변경점 |
|---|---|---|
| **Baseline** | NAT Gateway + Cross-AZ | 외부 LLM/CRM 트래픽이 NAT GW(\$0.045/GB)를 통과하고, Vector DB RAG 조회가 Cross-AZ(\$0.01/GB)로 발생 |
| **Option B** | VPC Private Endpoint + Same-AZ Affinity | 외부 LLM/CRM 트래픽을 VPC PrivateLink(\$0.01/GB)로 전환하고, Vector DB 조회의 90%를 Same-AZ(\$0/GB)로 국소화 |
| **Option C** | 프라이빗 자체 LLM + VPC Private Endpoint | LLM 트래픽을 프라이빗 서브넷 내부(\$0/GB)로 흡수하고, 외부 CRM만 Private Endpoint로 유지 |

---

## 2. 아키텍처 트래픽 경로 비교

```mermaid
flowchart LR
    subgraph Baseline["Baseline: NAT Gateway + Cross-AZ ($4,132.40/mo)"]
        B_APP["AI Agent App (AZ-a)"] -->|30,000 GB · $0.045/GB| B_NAT["NAT Gateway ($32.40/mo)"]
        B_APP -->|20,000 GB · $0.045/GB| B_NAT
        B_APP -->|50,000 GB · $0.01/GB| B_VDB["Vector DB (AZ-b)"]
        B_GW["API Gateway"] -->|15,000 GB · $0.09/GB| B_USR["End-User Clients"]
    end

    subgraph OptionB["Option B: VPC Endpoint + Same-AZ ($1,914.40/mo)"]
        P_APP["AI Agent App (AZ-a)"] -->|30,000 GB · $0.01/GB| P_VL["VPC Endpoint LLM ($7.20/mo)"]
        P_APP -->|20,000 GB · $0.01/GB| P_VS["VPC Endpoint CRM ($7.20/mo)"]
        P_APP -->|45,000 GB · $0.00/GB| P_VDBA["Vector DB (AZ-a)"]
        P_APP -->|5,000 GB · $0.01/GB| P_VDBB["Vector DB Failover (AZ-b)"]
        P_GW["API Gateway"] -->|15,000 GB · $0.09/GB| P_USR["End-User Clients"]
    end
```

---

## 3. 온톨로지 및 실행 파이프라인

| 파일 | 역할 |
|---|---|
| [`ontology/tbox.ttl`](ontology/tbox.ttl) | `Region`, `NetworkNode`, `PricingRule`, `ArchitectureOption`, `DataFlow` 클래스 및 단가·전송량 속성 정의 |
| [`ontology/abox.ttl`](ontology/abox.ttl) | AWS `us-east-1` 현실 단가(NAT GW \$0.045/GB + \$32.4/월, Internet Egress \$0.09/GB, Cross-AZ \$0.01/GB, VPC Endpoint \$0.01/GB + \$7.2/월)와 14개 데이터 흐름 선언 |
| [`ontology/shapes.ttl`](ontology/shapes.ttl) | 전송량 > 0, 단가/고정비 >= 0, 유효한 출발·도착 노드 및 리전 참조 여부를 검증하는 SHACL 제약 |
| [`queries/01-extract_flows.rq`](queries/01-extract_flows.rq) | 대안별 `DataFlow`, 전송량, 적용 `PricingRule`을 추출하는 SPARQL 질의 |
| [`scripts/analyze.py`](scripts/analyze.py) | `rdflib` 로드 -> `pyshacl` 검증 -> SPARQL 추출 -> 월간/연간 비용 및 절감률 계산 -> `outputs/report.json` 생성 |
| [`tests/test_example.py`](tests/test_example.py) | SHACL 통과, 추출 건수(14건), 대안별 정확 수식 및 비용 순서(`Option C < Option B < Baseline`) 회귀 검증 |

### 비용 계산식

각 아키텍처 대안 $a$ 의 월간 총 네트워크 비용 $C_a$ 는 흐름별 변동비 합과 대안 내 고유 과금 규칙(게이트웨이/엔드포인트) 고정비 합의 결합으로 계산됩니다.

$$
C_a = \sum_{f \in F_a} V_f \times p_{r(f)} + \sum_{r \in R_a} F_r
$$

여기서 $V_f$ 는 흐름 $f$ 의 월간 전송량(GB), $p_{r(f)}$ 는 적용 과금 규칙의 GB당 단가(\$/GB), $F_r$ 은 대안 $a$ 에서 사용된 고유 과금 규칙 $r$ 의 월간 고정비(\$/month)입니다.

---

## 4. 실행 결과 (`outputs/report.json` 기준)

```bash
python3 scripts/analyze.py
pytest -v
```

### 대안별 월간·연간 비용 요약

| 아키텍처 대안 | 월간 변동비 ($) | 월간 고정비 ($) | 월간 총비용 ($) | 연간 총비용 ($) | Baseline 대비 월 절감액 ($) | 절감률 (%) | 1,000요청당 네트워크비 ($) |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Baseline: NAT Gateway + Cross-AZ** | 4,100.00 | 32.40 | **4,132.40** | 49,588.80 | 0.00 | 0.00% | 0.413240 |
| **Option B: VPC Private Endpoint + Same-AZ Affinity** | 1,900.00 | 14.40 | **1,914.40** | 22,972.80 | **2,218.00** | **53.67%** | 0.191440 |
| **Option C: Self-Hosted LLM (Private) + VPC Endpoint** | 1,600.00 | 7.20 | **1,607.20** | 19,286.40 | **2,525.20** | **61.11%** | 0.160720 |

### 트래픽 카테고리별 비용 분해 ($/month)

| 트래픽 카테고리 | Baseline ($) | Option B ($) | Option C ($) | 핵심 변화 |
|---|---:|---:|---:|---|
| NAT Gateway (`$0.045/GB + $32.40`) | 2,282.40 | 0.00 | 0.00 | NAT GW 완전 제거로 **월 \$2,282.40 절감** |
| VPC Private Endpoint (`$0.01/GB + $7.20`) | 0.00 | 514.40 | 207.20 | PrivateLink 전환으로 외부 API 단가 78% 인하 |
| Cross-AZ Transfer (`$0.01/GB`) | 500.00 | 50.00 | 50.00 | Same-AZ Affinity(90%)로 **월 \$450.00 절감** |
| Same-AZ Internal (`$0.00/GB`) | 0.00 | 0.00 | 0.00 | 내부 RAG·자체 LLM 트래픽 무료 처리 |
| Internet Egress (`$0.09/GB`) | 1,350.00 | 1,350.00 | 1,350.00 | 최종 사용자 응답 구간(불가피 비용, 전체의 70~84%) |
| **합계** | **4,132.40** | **1,914.40** | **1,607.20** | **Option B 단독으로도 연간 \$26,616 절감** |

---

## 5. PM 의사결정 시사점

1. **즉시 실행 과제(Quick Win)는 Option B**: 별도 GPU 클러스터 운영 부담 없이 VPC Private Endpoint 도입과 Vector DB Same-AZ Affinity 설정만으로 월 **\$2,218.00(연간 \$26,616.00, 53.67%)** 의 네트워크 비용을 즉시 절감할 수 있습니다.
2. **Option C의 네트워크 절감(\$307.20/월 추가 절감)만으로 자체 LLM을 정당화할 수 없음**: Option C는 Option B 대비 월 \$307.20의 네트워크 비용만 추가 절감합니다. 따라서 자체 GPU 도입 여부는 네트워크 비용이 아니라 추론 토큰 단가와 GPU 고정비의 손익분기점([Example 03](../03-gpu_vs_external_api/README.md)) 및 데이터 주권(보안) 요구사항으로 판단해야 합니다.
3. **최적화 후 남는 최대 비용은 Internet Egress(\$1,350/월)**: Option B 적용 후에는 사용자 대상 응답 트래픽이 전체 네트워크 비용의 **70.5%** 를 차지합니다. 추가 절감이 필요하다면 응답 압축(gzip/brotli), CDN 캐싱, 불필요한 리치 페이로드 축소가 다음 우선순위입니다.
