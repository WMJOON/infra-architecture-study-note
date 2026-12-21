# 7. 애플리케이션과 API 보안 (Application & API Security)

> **상위 목차:** [Track 3 목차](README.md) · [개념 노트 전체 목차](../README.md) · **핵심 질문:** 애플리케이션과 API의 보안 요건은 무엇인가?

---

## 1. 개념 및 목적

**애플리케이션과 API 보안**(Application & API Security)은 사용자가 직접 상호작용하는 웹·모바일 화면, 백엔드 API, 그리고 AI Agent가 외부 도구를 호출하는 인터페이스에서 **비인가 접근, 입력 조작, 과다 데이터 노출, 남용(Abuse), 프롬프트 인젝션**을 구조적으로 차단하기 위한 보안 요건 체계다.

네트워크 방화벽이 "어디로 들어올 수 있는가"를 통제한다면, 애플리케이션·API 보안은 "허용된 경로로 들어온 요청이 정당한 권한·형식·빈도·의도에 부합하는가"를 검증한다. PM과 프로덕트 디자이너는 코딩 세부 구현을 작성하지 않더라도, PRD 단계에서 **법률 및 표준 → 위험 → 통제 항목 → 제품 요구사항 → 구현 → 검증 → 증빙**의 연결 고리를 이해하고, 인증·세션·오류 메시지·도구 실행 승인 UX·Rate Limit 정책을 기능 요구사항으로 명시해야 한다.

```mermaid
flowchart LR
    A["사용자 / AI Agent 요청"] --> B["WAF · API Gateway (TLS · Rate Limit)"]
    B --> C["인증 및 세션·토큰 검증"]
    C --> D["객체·속성 단위 인가 (BOLA/BOPLA 차단)"]
    D --> E["입력 검증 및 프롬프트 가드레일"]
    E --> F["비즈니스 로직 · 도구 실행 · LLM 호출"]
    F --> G["출력 검증 및 민감 필드 필터링"]
    G --> H["최소 정보 응답 및 보안 감사 로그"]
```

---

## 2. 보호 대상과 위험 유형

### 2.1 보호 대상

- **인증·세션 자산:** 로그인 세션, Access/Refresh Token, API Key, AI Agent 위임(Delegation) 토큰
- **API 엔드포인트 및 객체 리소스:** 사용자 프로필, 주문·결제 내역, 기업 문서, 관리자 설정 API
- **AI Agent 입출력 및 도구 실행 경로:** 사용자 프롬프트, RAG 검색 컨텍스트, Function Calling(Tool Use) 파라미터, 모델 생성 응답
- **서비스 가용성 및 비용 자원:** LLM 추론 토큰, 외부 유료 API 쿼터, 검색·계산 리소스

### 2.2 주요 위협 유형 (API + LLM 결합 관점)

| 영역 | 대표 위협 | 위협 내용 및 제품 영향 |
| :--- | :--- | :--- |
| API 인가 결함 | BOLA (Broken Object Level Authorization) | 요청 URL의 `order_id`나 `document_id`만 바꿔 타인의 데이터를 조회·수정하는 취약점 |
| API 인증 결함 | Broken Authentication | 약한 비밀번호, 장기 유효 토큰 탈취, MFA 미적용으로 계정 탈취 발생 |
| API 과다 노출 | BOPLA / Excessive Data Exposure | UI에는 일부만 보여 주지만 API 응답 JSON에 내부 권한 필드나 타인 PII를 그대로 포함해 전송 |
| API 자원 남용 | Unrestricted Resource Consumption | Rate Limit 부재로 봇·악성 사용자가 AI Agent API를 대량 호출해 장애 및 과금 폭탄 유발 |
| LLM 입력 조작 | Prompt Injection (직접·간접) | 사용자 입력이나 RAG 문서 내부의 악성 지시문이 시스템 프롬프트를 덮어써 비인가 도구 호출·정보 유출 유도 |
| LLM 정보 유출 | Sensitive Information Disclosure | 시스템 프롬프트, 내부 API 키, 타 사용자 컨텍스트가 모델 응답에 그대로 노출 |
| LLM 출력 처리 | Improper Output Handling | 모델이 생성한 HTML·Markdown·SQL·명령어를 검증 없이 화면 렌더링하거나 백엔드에 실행해 XSS·SQLi 유발 |
| LLM 과도한 권한 | Excessive Agency | AI Agent에게 삭제·결제·외부 메일 발송 등 고위험 도구 권한을 인간 확인 없이 부여 |

---

## 3. 관련 법률 및 국제 표준

| 구분 | 기준명 | 핵심 요구사항 | 우선순위 |
| :--- | :--- | :--- | :--- |
| 권고 프레임워크 | OWASP ASVS (Application Security Verification Standard) | 애플리케이션 보안 요구사항을 위험도별 3단계(L1 기본, L2 표준·민감 데이터, L3 고신뢰·금융/의료)로 정의 | 필수 (제품 보안 요건 기준선) |
| 권고 프레임워크 | OWASP API Security Top 10 (2023) | BOLA, Broken Authentication, BOPLA, 자원 소비 제한, SSRF 등 API 핵심 10대 취약점과 대응 원칙 제시 | 필수 (API 중심 SaaS·AI 서비스) |
| 권고 프레임워크 | OWASP Top 10 for LLM Applications | Prompt Injection, Sensitive Info Disclosure, Improper Output Handling, Excessive Agency 등 AI 앱 특화 위협 정의 | 필수 (AI Agent·생성형 AI 제품) |
| 국제 표준 | ISO/IEC 27002 (8.25~8.29) / ISO/IEC 27034 | 안전한 개발 생명주기(Secure SDLC), 시큐어 코딩, 보안 테스트, 애플리케이션 보안 요구사항 관리 | 높음 (엔터프라이즈·글로벌 기준) |
| 인증제도 | ISMS-P (시스템 및 서비스 보안관리) | 입력값 검증, 인증·세션 관리, 취약점 점검, 변경 관리 및 배포 전 보안 검토 이행 요구 | 높음 (국내 인증 대상 서비스) |
| 법률 | 개인정보 보호법(안전성 확보조치 기준) · 정보통신망법 | 안전한 인증수단 적용, 접근권한 관리, 침해사고 예방 및 웹·API 취약점 조치 의무 | 필수 (국내 서비스 운영 시) |
| 권고 프레임워크 | NIST SSDF (SP 800-218) | 기획·설계·구현·검증 전 단계의 보안 개발 관행과 위협 모델링(Threat Modeling) 체계화 | 참고 (개발 프로세스 성숙화) |

> **해석 유의사항:** OWASP 문서는 법적 강제력이 있는 법률이 아니라 글로벌 보안 커뮤니티가 유지하는 권고 기준이다. 다만 많은 고객사 보안 실사와 인증 심사에서 실질적 기준선(Baseline)으로 참조된다. 실제 적용 수준(예: ASVS L1 vs L2 vs L3)은 서비스의 데이터 민감도, 규제 산업 여부, 계약 조건에 따라 결정해야 하며 본 표는 법률 자문이나 감사 매핑을 대체하지 않는다.

---

## 4. 적용 대상과 적용 조건

| 검증 수준 / 적용 조건 | 대상 제품 유형 | 핵심 적용 요건 |
| :--- | :--- | :--- |
| OWASP ASVS Level 1 | 공개 정보 중심의 저위험 웹·API, 초기 프로토타입 | 자동화 스캔과 기본 침투 테스트로 검증 가능한 필수 방어선(인증, 입력 검증, TLS, 기본 인가) |
| OWASP ASVS Level 2 | 대부분의 B2B SaaS, 개인정보·기업 기밀을 처리하는 AI Agent 제품 | 객체 단위 인가, 세션 수명·회전, 위협 모델링, 의존성 관리, 감사 로깅 등 표준 방어선 |
| OWASP ASVS Level 3 | 금융·의료·결제·핵심 인프라 등 고위험 도메인 | 심층 위협 모델링, 강력한 MFA·하드웨어 키, 이중 승인, 고강도 코드 리뷰 및 정기 모의해킹 |
| AI Agent 도구 실행 연동 | LLM이 조회 외에 쓰기·결제·외부 전송 API를 호출하는 경우 | 위임 권한 축소(Least Privilege Delegation), 고위험 액션 Human-in-the-Loop(HITL) 승인 UI 필수 |

---

## 5. 제품 설계 요구사항

PRD 단계에서 위협 모델링(예: STRIDE 관점으로 스푸핑·변조·권한 상승 점검)을 수행하고 아래 요구사항을 기능 명세에 포함해야 한다.

| 요구사항 ID | 추적 출처 (표준/프레임워크 → 위험) | 제품·UX 설계 요구사항 |
| :--- | :--- | :--- |
| `REQ-APP-01` | OWASP API Top 10 (API1·API3) → BOLA·과다 데이터 노출 | 모든 조회·수정 API는 요청자의 테넌트·소유권·역할을 서버 측에서 검증하고, 화면에 필요한 필드만 응답하도록 DTO 스키마를 명시한다. |
| `REQ-APP-02` | OWASP ASVS (V2·V3) → 세션·토큰 탈취 | 관리자 및 민감 기능은 MFA를 지원하며, Access Token은 단기 수명으로 설정하고 로그아웃·비밀번호 변경·권한 회수 시 기존 세션을 즉시 무효화한다. |
| `REQ-APP-03` | OWASP API Top 10 (API4) → 자원 고갈·과금 남용 | 사용자·테넌트·엔드포인트별 Rate Limit 및 일일 토큰 쿼터를 정책으로 정의하고, 한도 초과 시 명확한 안내 메시지(`429 Too Many Requests`)와 재시도 가이드를 UX에 반영한다. |
| `REQ-APP-04` | OWASP LLM Top 10 (LLM01·LLM06) → 프롬프트 인젝션·과도한 권한 | AI Agent가 데이터 변경·삭제·외부 발송 등 비가역적 도구를 실행하기 전, 대상·파라미터·영향을 요약해 보여 주고 사용자의 명시적 확인(HITL)을 받는 UI를 필수 적용한다. |
| `REQ-APP-05` | OWASP ASVS (V7)·LLM05 → 오류 정보 노출·출력 인젝션 | 사용자 화면의 오류 메시지는 스택 트레이스나 내부 시스템 구조를 숨기고 일반화된 안내와 추적 ID만 표시하며, AI 생성 Markdown·링크는 안전한 렌더링 규칙(XSS 차단)을 적용한다. |

---

## 6. 기술적·관리적 통제 방법

### 6.1 기술적 통제

1. **입력 검증과 출력 인코딩:** 모든 API 입력은 서버 측에서 타입·길이·허용 값(Allowlist)을 검증한다. 데이터베이스 질의는 파라미터화 쿼리(Prepared Statement)를 사용하고, AI 출력은 화면 렌더링 전 HTML 살균(Sanitization)을 수행한다.
2. **객체·속성 단위 인가 강제:** 인증(Authentication) 성공만으로 리소스 접근을 허용하지 않고, 매 요청마다 주체(User 또는 AI Agent)가 해당 객체와 필드에 대한 권한이 있는지 정책 엔진 또는 서비스 계층에서 검증한다.
3. **세션·토큰 및 위임 보안:** AI Agent가 사용자를 대신해 백엔드 API를 호출할 때는 서비스 전역 관리자 키를 쓰지 않고, 사용자의 권한 범위를 넘지 않는 단기 위임 토큰(Scoped Delegation Token)을 발급한다.
4. **Rate Limiting과 봇·남용 방어:** API Gateway·WAF 계층에서 IP, 사용자, 테넌트 기준의 속도 제한과 LLM 토큰 버킷 제한을 적용하고, 비정상 호출 패턴을 자동 차단한다.
5. **프롬프트·도구 가드레일:** 시스템 지시문과 비신뢰 입력(사용자 입력·외부 RAG 문서)을 구조적으로 분리하고, 도구 호출 전 허용된 스키마·권한 범위·대상 리소스를 서버 코드에서 재검증한다.

### 6.2 관리적 통제

1. **PRD 단계 위협 모델링 (Shift-Left Security):** 주요 기능이나 외부 API·AI 도구 연동이 추가될 때 PM·디자이너·엔지니어가 함께 "누가, 어떤 경로로 악용할 수 있는가"를 30분 이상 사전 점검한다.
2. **Secure SDLC 게이트 운영:** 코드 리뷰, 정적 분석(SAST), 오픈소스 취약점 스캔(SCA), 동적 테스트(DAST)를 CI/CD 파이프라인에 통합하고 치명적(Critical/High) 취약점은 배포를 차단한다.
3. **정기 모의해킹 및 AI 레드티밍:** 연 1회 이상 외부 모의해킹을 수행하고, AI Agent 서비스는 프롬프트 인젝션·권한 우회 시나리오 중심의 레드티밍을 병행한다.

---

## 7. 검증 방법 및 증빙 자료

| 통제 영역 | 검증 방법 | 감사·고객 실사용 증빙 자료 |
| :--- | :--- | :--- |
| 설계·위협 모델링 | 출시 전 보안 아키텍처 리뷰 및 위협 모델링 워크숍 | 위협 모델링 문서, PRD 보안 요구사항 체크리스트 |
| 코드·의존성 보안 | CI/CD 내 SAST·SCA·비밀키 스캔 자동 실행 | 파이프라인 스캔 결과 리포트, 취약점 조치 이력(티켓 링크) |
| API 인증·인가·Rate Limit | 자동화 API 보안 테스트(BOLA·권한 우회·429 동작 검증), DAST | API 보안 테스트 결과서, Rate Limit 정책표 및 부하·차단 테스트 로그 |
| AI Agent 입출력 보안 | 프롬프트 인젝션·도구 권한 우회·XSS 출력 레드티밍 테스트 | AI 레드티밍 결과 보고서, HITL 승인 UX QA 증빙 |
| 제3자 검증 | 외부 전문 기관 모의해킹 및 취약점 개선 확인 점검 | 모의해킹 결과 보고서, 취약점 보완 완료 확인서(Remediation Report) |

---

## 8. 기존 실습 예제 및 개념 노트 연결

애플리케이션과 API 보안이 네트워크 경계 및 AI Agent 권한 위임과 어떻게 맞물리는지 아래 문서를 함께 확인한다.

- **AI Agent 위임 권한과 인가 실습:** [02. Agent Delegation & IAM](../../02-examples/02-agent_delegation_iam/README.md) — AI Agent가 사용자 권한을 위임받아 API를 호출할 때 권한 상승과 과도한 도구 실행(Excessive Agency)을 막는 구조를 실습한다.
- **전송 구간 보안:** [06. HTTP와 TLS](../01-network_security/06-HTTP와_TLS.md) — API 통신의 기밀성과 무결성을 보장하는 HTTP/TLS 기반을 다룬다.
- **경계 차단과 WAF:** [10. Firewall](../01-network_security/10-Firewall.md) — 네트워크 방화벽과 애플리케이션 계층 방어(WAF)의 역할 차이를 연결한다.
- **API 진입점과 트래픽 제어:** [11. Proxy와 Load Balancer](../01-network_security/11-Proxy와_Load_Balancer.md) — 리버스 프록시와 API Gateway에서 Rate Limiting, TLS 종단, 라우팅 통제가 이루어지는 위치를 확인한다.
- **인증·인가 모델 심화:** [13. IAM과 Zero Trust](../01-network_security/13-IAM과_Zero_Trust.md) — RBAC, ABAC, ReBAC 및 OAuth 2.0/OIDC 기반 접근 제어 원칙을 상세히 다룬다.

---

## 9. PM·Designer·Engineer 책임 구분

| 활동 영역 | Product Manager (PM) | Product Designer | Engineer (Frontend / Backend / Security) |
| :--- | :--- | :--- | :--- |
| 보안 수준·위협 모델링 | 서비스 위험도에 맞는 ASVS 목표 수준 설정, 위협 모델링 일정 반영 | 고위험 플로우(결제·삭제·권한 변경) 식별 및 방어적 UX 설계 참여 | 공격 표면 분석, 위협별 기술 통제 설계 및 구현 |
| 인증·세션·Rate Limit | MFA 적용 대상, 세션 타임아웃, 플랜별 API 호출·토큰 쿼터 정책 수립 | 로그인·MFA·세션 만료 재인증·한도 초과(`429`) 안내 UX 설계 | 토큰 발급·검증·무효화, API Gateway Rate Limiter 구현 |
| API 인가 및 데이터 노출 | 역할별 접근 가능 객체·필드 매트릭스 정의 | 역할별 화면 노출 상태와 권한 없음(`403`) 상태 UX 설계 | 서버 측 객체·속성 단위 인가(BOLA/BOPLA 차단) 및 DTO 필터링 구현 |
| AI Agent 도구·출력 안전 | 고위험 도구 목록과 HITL 필수 기준 확정, 레드티밍 수용 기준 승인 | 도구 실행 전 승인 모달, 영향 요약, 안전 오류 메시지 UX 설계 | 위임 토큰 스코프 제한, 입력·출력 살균, 가드레일 및 CI/CD 보안 스캔 구축 |

---

## 10. 공식 출처 및 문서 버전

- **OWASP — Application Security Verification Standard (ASVS):** https://owasp.org/www-project-application-security-verification-standard/
- **OWASP — API Security Top 10 (2023):** https://owasp.org/API-Security/
- **OWASP — Top 10 for Large Language Model Applications:** https://genai.owasp.org/llm-top-10/
- **NIST — Secure Software Development Framework (SSDF, SP 800-218):** https://csrc.nist.gov/projects/ssdf
- **ISO — ISO/IEC 27002:2022:** https://www.iso.org/standard/75652.html
- **한국인터넷진흥원(KISA) — ISMS-P 인증기준 및 소프트웨어 개발보안 가이드:** https://isms.kisa.or.kr/

> **문서 버전 및 기준일:** v1.0 (기준일: 2026-12-21). 본 노트는 제품 기획·설계 및 학습을 위한 개념 정리이며 법률 자문이나 인증 심사용 매핑을 대체하지 않는다. 실제 제품 적용 시 서비스 도메인, 노출 환경, 규제 요건에 맞춰 보안 담당자와 검증 수준을 확정해야 한다.
