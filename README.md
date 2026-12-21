# 인프라 · 네트워크 · 시스템 아키텍처 학습 노트 (`infra-architecture-study-note`)

> **버전:** `v0.3.0` · **구성:** 개념 노트 2트랙 26편 완료 · 실전 의사결정 예제 6종(16개 로드맵 · TTL/SHACL/SPARQL + Python/SciPy + pytest) · 꼬리 질문 `04-questions/` · **공개 범위:** `Public` · **자매 노트:** [w3c-ontology-study-notes](https://github.com/WMJOON/w3c-ontology-study-notes) · [data-analysis-study-note](https://github.com/WMJOON/data-analysis-study-note)

“**온톨로지(의미적 제약)와 데이터 분석·경영과학(확률·최적화)이 실제로 동작하는 네트워크·보안·시스템 아키텍처(기술적 제약)를 이해하고 신뢰 경계(Trust Boundary)를 설계한다**”는 취지로 정리하는 학습 필기노트입니다.

---

## 1. 폴더 구조

```text
infra-architecture-study-note/
├── docs/
│   ├── 01-학습_로드맵.md               # 26편 전체 커리큘럼 로드맵
│   └── dds/                            # DDS Turtle ABox + SHACL 검증 결과 (41/41 PASS)
└── notes/
    ├── 01-concepts/
    │   ├── 01-network_security/        # Track 1. 네트워크 · 보안 아키텍처 (14편 완료)
    │   └── 02-system_architecture/     # Track 2. 시스템 아키텍처 · 분산 설계 (12편 완료)
    ├── 02-examples/                    # 온톨로지 + 정량 의사결정 실행 예제 (6종 완료 / 16개 로드맵)
    └── 04-questions/                   # 꼬리 질문 · 실무 보안/아키텍처 점검 Q&A
```

---

## 2. 빠른 바로가기

| 영역 | 바로가기 | 요약 |
|---|---|---|
| **개념 노트** | [notes/01-concepts/README.md](notes/01-concepts/README.md) | Track 1(네트워크·보안 14편) + Track 2(시스템 아키텍처·분산 설계 12편) 전체 26편 |
| **실전 예제** | [notes/02-examples/README.md](notes/02-examples/README.md) | 온톨로지(TTL·SHACL·SPARQL) × 정량 분석(SciPy·Monte Carlo) 실행 예제 6종(16개 로드맵) |
| **꼬리 질문** | [notes/04-questions/README.md](notes/04-questions/README.md) | 베스천 우회 경로 등 실무 의문점 Q&A |
| **학습 로드맵** | [docs/01-학습_로드맵.md](docs/01-학습_로드맵.md) | 26편 전체 학습 순서와 핵심 질문 |
| **구조화 검증** | [docs/dds/구조화_결과.md](docs/dds/구조화_결과.md) | 전 문서 DDS(RDF/Turtle) 변환 및 SHACL 검증 결과 (`41/41 PASS`) |

---

> **릴리스 이력:**
> - `v0.3.0` (2026-12-21) — `notes/02-examples/` 4트랙 16개 예제 마스터 체계 신설 및 **우선순위 1~6번 실행 예제 6종**(`01-network_traffic_cost`, `02-ai_inference_unit_economics`, `03-gpu_vs_external_api`, `05-capacity_planning`, `06-model_routing_optimization`, `09-network_reachability`) 완비(각 TTL·SHACL·SPARQL·Python/SciPy·pytest), 전 문서 DDS/SHACL `41/41 PASS`.
> - `v0.2.0` (2026-12-21) — Track 2 시스템 아키텍처·분산 설계 나머지 11편(`02-분산 시스템` ~ `12-경영과학과 자원 최적화`, 쿠버네티스·복원력·용량 계획 포함) 전면 완간으로 26편 전체 커리큘럼 완료, 전 문서 DDS/SHACL `34/34 PASS`.
> - `v0.1.0` (2026-12-21) — 저장소 신설: Track 1 네트워크·보안 아키텍처 14편(`01-IP 주소` ~ `14-Logging과 Observability`) + Track 2 시스템 아키텍처 설계(`01`) + 꼬리 질문(`01-베스천 우회 경로`) 및 26편 로드맵 공개.
