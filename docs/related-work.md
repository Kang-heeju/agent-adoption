# 관련 연구 조사와 보강 방안

> 2026-12-03 조사. 결과 보고서 2절(관련 연구)과 6절(한계)의 재료다. 보강 실험의 수치는 [주간 보고](weekly-report.md)의 "제출 후 보강"에 있다.

## 조사 방법과 주의

- arXiv를 네 주제로 나눠 병렬로 조사했다: 생성형 검색 최적화(GEO), 쇼핑 에이전트의 선택 행동, 웹 페이지의 에이전트 가독성, LLM 평가의 통계·방법론. 주제마다 초록 페이지에서 제목·저자·날짜를 확인한 논문만 남겼다(주제별 22–24편, 겹치는 것 포함).
- **원문과 직접 대조한 것은 아래 "핵심 6편"뿐이다.** 그 밖의 수치는 조사 과정의 요약을 거친 값이므로, 보고서에 인용하기 전에 원문 표와 한 번 더 맞춰 본다.
- 2026년 논문 가운데 1인 프리프린트(2607.04429, 2609.35815, 2609.23270)는 심사 여부를 확인하지 못했다. 근거 비중을 낮게 둔다.

### 핵심 6편 (원문 대조 완료)

| arXiv | 제목 | 우리에게 중요한 내용 (원문에서 확인) |
|---|---|---|
| [2611.30546](https://arxiv.org/abs/2611.30546) (2026-11) | Fetch, Read, Reuse: How AI Search Agents Bend the Web's Rules | OpenAI·Anthropic·xAI의 fetch는 자바스크립트로만 나오는 글을 읽지 못한다. `<script>` 안의 데이터와 JSON-LD는 답에 나오지 않는다. **OpenAI·Anthropic은 2MB까지 페이지 끝의 내용도 읽었고**, xAI는 앞 0.5MB만 읽었다 |
| [2506.11097](https://arxiv.org/abs/2506.11097) (2025-06, NeurIPS 2025 D&B) | C-SEO Bench: Does Conversational SEO Work? | 대화형 검색 최적화 기법 대부분이 효과가 없다. Wilcoxon 부호순위 검정 + Holm–Bonferroni 보정. 모델 4종(gpt-4o-mini, claude-3-5-haiku, o3, o4-mini). 쓰는 쪽이 늘수록 이득이 준다 |
| [2411.00640](https://arxiv.org/abs/2411.00640) (2024-11) | Adding Error Bars to Evals: A Statistical Approach to Language Model Evaluations | 묶음으로 뽑힌 문항은 군집 표준오차, 같은 문항으로 비교할 때는 문항별 차이로 추론, 반복 시행은 문항별로 평균한 뒤 표준오차 |
| [2508.02630](https://arxiv.org/abs/2508.02630) (2025-08) | What Is Your AI Agent Buying? Evaluation, Biases, Model Dependence, & Emerging Implications for Agentic E-Commerce | 쇼핑 에이전트의 위치 편향이 크고 모델·버전마다 다르다. 판매자가 상품 설명을 고쳐 점유율이 유의하게 오른 경우는 실험의 33%다 |
| [2611.01126](https://arxiv.org/abs/2611.01126) (2026-10) | Do GEO Gains Survive the Live Web? Evaluating In-the-Wild Visibility Gains of Generative Engine Optimization via LIVE-GEO | 고쳐 쓴 상품 페이지를 실제 웹에 올려 원본과 비교. 원본이 1위로 뽑힌 비율이 Claude API는 44.9%인데 ChatGPT 2.5%, Gemini 10.0%, Grok 0.0%다: **모델에 따라 결론이 뒤집힌다** |
| [2607.12056](https://arxiv.org/abs/2607.12056) (2026-07) | Designing Agent-Ready Websites for AI Web Agents: A Framework for Machine Readability, Actionability, and Decision Reliability | 상품·가격은 그대로 두고 사이트 표현만 바꾸면 과제 성공이 74/150(49.3%) → 134/150(89.3%). 모의 쇼핑몰 1곳, 모델 3종 |

## 1. 선행 연구에 견준 우리 위치

**가장 가까운 연구**

| 논문 | 닮은 점 | 다른 점 |
|---|---|---|
| E-GEO ([2511.20867](https://arxiv.org/abs/2511.20867)) | 상품 설명을 사실 보존 조건으로 고치고 경쟁 상품 사이에서의 순위 변화를 봄 | 입력이 아마존 설명문(정제된 글)이고, 모델이 값을 맞게 읽었는지는 재지 않음 |
| LIVE-GEO (2611.01126) | 사실을 고정한 원본·수정본을 같은 후보군에서 비교, 충실도 검사기 | 가상 브랜드 80개. 검사기는 표시만 하고 걸러내지 않음 |
| C-SEO Bench (2506.11097) | 문서 앞 요약(우리 "요약 문장"과 같은 종류)의 효과를 검정으로 따짐 | 순위만 잼. 결론("대부분 효과 없음")은 우리 채택률 결과와 같은 방향 |
| Agent-Ready Websites (2607.12056) | 표현만 바꾼 전후 비교, 읽기 과제에서 큰 개선 | 모의 사이트 1곳, 수정 유형별 분리 없음(저자가 한계로 적음) |
| Fetch, Read, Reuse (2611.30546) | fetch 단계에서 무엇이 빠지는지 실측 | 심어 둔 코드를 쓰는 인공 페이지. 이미지와 변환 과정은 다루지 않음 |

**내세울 수 있는 점**

1. **읽기와 선택을 따로 잰다.** GEO 문헌은 거의 전부 순위·인용만 재고, 모델이 가격·스펙을 맞게 읽었는지는 재지 않는다. 사람이 검수한 정답으로 인지 정확도를 재고 같은 수정의 채택률 효과를 나란히 본 설계는 조사한 논문에 없었다.
2. **입력이 현실적이다.** 선행 연구의 입력은 정제된 글이다. 우리는 실제 HTML을 변환한 결과를 쓰므로 정보가 이미지·스크립트에만 있는 문제가 드러난다.
3. **실제 한국 쇼핑몰 페이지, 실제 검색 결과의 경쟁 페이지.** 선행 연구는 영어, 아마존이나 가상 브랜드가 중심이다.
4. **수정이 구조적이고 검사를 통과해야 한다.** 문장을 고쳐 쓰는 대신 숨은 정보를 글로 옮기고 순서를 바꾼다. 사실 불변 검사를 통과한 사본만 잰다.
5. **손실 원인을 항목마다 가른다.** 원본 HTML에 없음, 렌더링 뒤에만 있음, 이미지에만 있음, 변환 중 손실, 길이 제한.

## 2. 우리 결과와 맞는 것, 부딪히는 것

우리 결과: 표현만 고쳐도 인지 정확도는 크게 오르고, 채택률은 일부 페이지에서만 오른다.

**맞는 것**

- 채택률이 일부에서만 크게 오른다: 2508.02630(유의한 상승 33%), 2506.11097(대부분 무효).
- JSON-LD·meta description만 넣은 사본은 인지 정확도가 한 문항도 변하지 않았다(결과 보고서 7.2절): 2611.30546에서 JSON-LD 속 내용은 세 서비스 모두 답에 나오지 않았다.
- 자바스크립트 의존 손실: 2611.30546에서 어떤 서비스도 스크립트를 실행하지 않았다.
- 전달되지 않은 정보는 더 좋은 모델도 읽지 못한다(중급 모델 확인): 손실이 모델 앞 단계에서 일어난다는 2611.30546의 관찰과 같다.
- 인지 정확도 개선의 방향과 크기: 2607.12056(49.3% → 89.3%).
- 채택이 한 후보로 쏠린다(원본 0%·100%가 많다): [2606.17443](https://arxiv.org/abs/2606.17443), [2608.22697](https://arxiv.org/abs/2608.22697)이 같은 쏠림을 보고한다. [2610.25843](https://arxiv.org/abs/2610.25843)은 선택률 100%를 "높다"가 아니라 "구별할 수 없다"로 읽어야 한다고 지적한다.

**부딪히거나 구분해 써야 할 것**

- **"사실을 보존한 재작성은 효과가 없다"**([2611.07614](https://arxiv.org/abs/2611.07614), 2506.11097). 우리는 일부 페이지에서 큰 상승을 봤다. 두 연구의 재작성은 이미 글로 읽히는 내용의 문체를 바꾼 것이고, 우리 효과는 에이전트가 받지 못하던 정보를 받게 만든 데서 나온다(아래 보강 3: 개선 쌍의 96.5%는 수정 전에 답하지 못한 문항). **"문체 재작성은 효과가 약하고, 빠진 정보를 전달되게 하는 수정은 효과가 있다"**로 쓰면 양쪽과 모순되지 않는다. 이미 잘 읽히는 페이지에서 요약 문장만으로 채택률이 오른다는 주장은 하지 않는다.
- **길이 제한.** 우리는 30,000자에서 자른다. 2611.30546에서 OpenAI·Anthropic은 2MB까지 읽었다. 30,000자는 "토큰 예산을 둔 에이전트의 한 설정"으로 적고, 제한이 없을 때의 수치를 함께 낸다(보강 4).
- **모델 의존.** 2611.01126에서 Claude만 원본을 선호했고 다른 엔진은 수정본을 훨씬 선호했다. 우리 결과는 Claude 계열에서의 결과로 한정해야 하며, 다른 회사 모델에서는 채택률 효과가 더 클 수도 있다(보강 5).
- **시각 에이전트.** 브라우저·시각 에이전트는 렌더링 결과와 이미지를 본다([2604.01535](https://arxiv.org/abs/2604.01535)). "이미지에만 있음" 손실은 fetch형 에이전트에 한정된다고 범위를 밝힌다.

## 3. 지적받을 약점과 대응

| 약점 | 근거 | 대응 | 상태 |
|---|---|---|---|
| 같은 문항의 반복 시행을 독립으로 보고 McNemar에 넣었다 | 2411.00640, [2512.06710](https://arxiv.org/abs/2512.06710) | 항목·페이지 단위 검정과 구간으로 다시 분석 | 12/3 완료 (보강 1) |
| 페이지 19개를 보정 없이 검정, 전체 효과의 구간 없음 | 2506.11097, [1709.09500](https://arxiv.org/abs/1709.09500), [2010.06595](https://arxiv.org/abs/2010.06595) | Holm 보정, 페이지 평균 변화의 t 구간·부트스트랩 구간, 잡을 수 있는 최소 변화 | 12/3 완료 (보강 1) |
| 수정이 넣는 표기와 채점 기준이 같다 (순환성) | [2509.01790](https://arxiv.org/abs/2509.01790), [2511.04703](https://arxiv.org/abs/2511.04703) | 개선 쌍을 "답하지 못함"과 "다른 표기로 답함"으로 나눔 | 12/3 완료 (보강 3) |
| 30,000자 절단이 실제 서비스를 대표하는가 | 2611.30546 | 제한별 전달 정답 수, 잘리는 5개 페이지를 제한 없이 재측정 | 12/3 완료 (보강 4) |
| 채택률의 시행 간 변동 기준이 없다 | 2611.01126, [2609.01519](https://arxiv.org/abs/2609.01519) | 원본을 같은 조건으로 한 번 더 측정 | 12/3 완료 (보강 2) |
| 위치 편향 | 2508.02630, [2509.25609](https://arxiv.org/abs/2509.25609) | 설계에서 이미 위치를 시행마다 돌렸다. 위치별 채택률을 보고 | 12/3 완료 (보강 1) |
| 모델이 한 회사 | 2611.01126, 2508.02630, [2409.20303](https://arxiv.org/abs/2409.20303) | 중급 모델을 19개 전체로 확대(같은 회사). 다른 회사 모델은 OpenRouter 백엔드를 준비함 | 중급 모델 12/3 완료. 다른 회사는 키 필요 (보강 5) |
| 정답 검수자 1명 | [2502.03461](https://arxiv.org/abs/2502.03461) | 두 번째 검수자가 50개 이상을 독립 검수해 일치율 보고 | 사람이 해야 함 |
| 질의가 페이지당 1개, 채택률 천장 | 2610.25843, [2502.01349](https://arxiv.org/abs/2502.01349) | 가격·스펙 제약을 뺀 넓은 질의를 추가 | 평가셋 변경이라 리드 결정 필요 |
| 길이만 늘어난 효과와 구분 안 됨 (위약 대조 없음) | [2607.14035](https://arxiv.org/abs/2607.14035), 2610.25843 | 길이를 맞춘 무의미한 글을 넣은 사본과 비교 | 하지 않음. 한계에 적음 |
| 우리 페이지만 고친다 | 2506.11097, 2606.17443 | 경쟁 페이지도 고친 조건 | 하지 않음. 한계에 적음 |
| 검색에 걸리는 단계를 다루지 않는다 | [2610.15033](https://arxiv.org/abs/2610.15033) | 추정 대상을 "후보에 든 상태에서의 효과"로 명시 | 서술로 대응 |

## 4. 주제별 참고 논문

원문 대조는 하지 않았다(위 "주의"). 인용 전에 확인한다.

**생성형 검색 최적화**

| arXiv | 제목 | 요점 |
|---|---|---|
| [2311.09735](https://arxiv.org/abs/2311.09735) | GEO: Generative Engine Optimization | 출발점. 지표가 인용 문장의 단어 비중이고 검정이 없다 |
| [2406.03589](https://arxiv.org/abs/2406.03589) | Ranking Manipulation for Conversational Search Engines | 실제 상품 페이지 사용. 순위 요인의 영향이 모델마다 다르다 |
| [2511.20867](https://arxiv.org/abs/2511.20867) | E-GEO: A Testbed for Generative Engine Optimization in E-Commerce | 사실 보존 재작성의 평균 이득이 작다(판에 따라 수치가 크게 다르므로 최신판 기준으로 인용) |
| [2603.10700](https://arxiv.org/abs/2603.10700) | Structured Linked Data as a Memory Layer for Agent-Orchestrated Retrieval | JSON-LD만 추가한 효과는 작다 |
| [2605.25517](https://arxiv.org/abs/2605.25517) | What Gets Cited: Competitive GEO in AI Answer Engines | 가격·스펙이 문서에 있고 없고가 구조보다 훨씬 크게 작용 |
| [2607.14035](https://arxiv.org/abs/2607.14035) | Optimizing Visibility in Generative Engines: A Critical Survey of Generative Engine Optimization (2023-2026) | 재현되는 요인은 주제 관련성과 위치뿐. 군집 부트스트랩, 길이 맞춘 대조 권고 |
| [2610.15033](https://arxiv.org/abs/2610.15033) | What Drives AI Citations? Content, Retrieval and Model Knowledge in Generative Engine Optimization (GEO) | 인용 변동은 검색 단계가 페이지 속성보다 훨씬 크게 설명 |

**쇼핑 에이전트의 선택**

| arXiv | 제목 | 요점 |
|---|---|---|
| [2510.25779](https://arxiv.org/abs/2510.25779) | Magentic Marketplace: An Open-Source Environment for Studying Agentic Markets | 먼저 온 제안을 고르는 편향. 후보가 늘면 선택 품질 하락 |
| [2509.25609](https://arxiv.org/abs/2509.25609) | A Framework for Studying AI Agent Behavior: Evidence from Consumer Choice Experiments | 모델 17종. 순서 효과의 방향이 모델마다 엇갈린다 |
| [2610.25843](https://arxiv.org/abs/2610.25843) | A Cue's Hidden Price: Auditing Seller Influence on AI Shoppers | 선택률은 천장에서 구별력을 잃는다. 내용 없는 문장도 선택을 움직인다 |
| [2611.07614](https://arxiv.org/abs/2611.07614) | The Popular Get More Popular: Auditing Brand Bias in Generative Search | 사실 보존 재작성의 효과는 0에 가깝고 브랜드 인지도가 더 크다 |
| [2610.03195](https://arxiv.org/abs/2610.03195) | Source Preference in the Wild: How LLM Agents Favor Items by Source, and How to Reduce It | 빠진 정보를 채워 주면 출처 선입견이 준다 |
| [2608.22697](https://arxiv.org/abs/2608.22697) | Does Rank Still Matter? Position Bias When AI Agents Shop on Our Behalf | 위치는 열람에 영향, 선택 단계의 영향은 추론이 약할 때 집중 |
| [2609.18729](https://arxiv.org/abs/2609.18729) | "If I Had to Buy Just ONE: Galaxy S26 Ultra": Auditing AI-Generated Product Recommendations | API 결과가 실제 서비스 화면을 잘 대표하지 못한다 |

**웹 페이지의 에이전트 가독성**

| arXiv | 제목 | 요점 |
|---|---|---|
| [2411.02959](https://arxiv.org/abs/2411.02959) | HtmlRAG: HTML is Better Than Plain Text for Modeling Retrieved Knowledge in RAG Systems | 정리한 글 형식끼리의 차이는 작고, 원본 HTML 그대로는 나쁘다 |
| [2605.21097](https://arxiv.org/abs/2605.21097) | WCXB: A Multi-Type Web Content Extraction Benchmark | 본문 추출기는 상품 페이지에서 약하다(2주차의 "전체 변환" 결정과 맞음) |
| [2610.17378](https://arxiv.org/abs/2610.17378) | Get In, Decide, Prove: A Merchant-Side Readiness Benchmark for Agentic Commerce | 판매자 사이트를 항목별로 판정. 우리 "항목별 정답 + 원인"과 구조가 비슷 |
| [2609.34951](https://arxiv.org/abs/2609.34951) | AX is the New AEO | 실제 사이트 1,056곳. 주된 실패는 지어내기가 아니라 누락 |
| [2604.01535](https://arxiv.org/abs/2604.01535) | Read More, Think More: Revisiting Observation Reduction for Web Agents | 정보가 많은 입력은 상위 모델에 이득, 하위 모델에 손해 |
| [2611.38549](https://arxiv.org/abs/2611.38549) | Agent-Targeted Cloaking on the Web | 약 5곳 중 1곳이 신원을 밝힌 에이전트를 거부 |
| [2610.38361](https://arxiv.org/abs/2610.38361) | Manifest-Assisted Retrieval in Artificial Intelligence Search: Evidence Gaps and a Security Evaluation | llms.txt를 실제로 요청하는 도구가 거의 없다 |

**평가 통계·방법론**

| arXiv | 제목 | 요점 |
|---|---|---|
| [2503.01747](https://arxiv.org/abs/2503.01747) | Position: Don't Use the CLT in LLM Evals With Fewer Than a Few Hundred Datapoints | 표본이 작으면 정규 근사·부트스트랩 구간이 실제보다 좁다 |
| [2512.06710](https://arxiv.org/abs/2512.06710) | Stochasticity in Agentic Evaluations: Quantifying Inconsistency with Intraclass Correlation | ICC로 문항 간·시행 간 변동을 나눠 보고 |
| [1709.09500](https://arxiv.org/abs/1709.09500) | Replicability Analysis for Natural Language Processing: Testing Significance with Multiple Datasets | "유의한 것의 개수"를 그대로 세면 안 된다 |
| [2010.06595](https://arxiv.org/abs/2010.06595) | With Little Power Comes Great Responsibility | 검정력이 낮으면 유의하게 나온 효과가 과장된다 |
| [2511.04703](https://arxiv.org/abs/2511.04703) | Measuring what Matters: Construct Validity in Large Language Model Benchmarks | 채점 형식과 측정 대상이 얽히는지 확인, 한계 체크리스트 |
| [2409.20303](https://arxiv.org/abs/2409.20303) | A Looming Replication Crisis in Evaluating Behavior in Language Models? Evidence and Solutions | 한 설정의 개입 효과가 다른 모델에서 재현되지 않는 사례 |
| [2604.03244](https://arxiv.org/abs/2604.03244) | AI Evaluation Should Require Standardized Item-Level Data Releases | 항목 단위 자료 보존 권고: 우리가 시행 기록을 남긴 점은 강점 |

"모델 몇 종이면 일반화"라는 기준은 문헌에 없다. 쇼핑 선택 연구의 모델 수는 최소 3종(3개 회사), 중앙값 6종 안팎이다. 한 종만 쓴 선택 편향 연구는 찾지 못했다.
