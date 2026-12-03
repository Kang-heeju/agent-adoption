import { useEffect, useRef, useState, type FormEvent, type MouseEvent } from "react";
import { ApiError } from "../api/client";
import type { TextMetrics } from "../api/analysisResult";
import type { Job } from "../api/types";
import type { FactView } from "../lib/facts";
import { formatChars } from "../lib/format";
import { CAUSE_LABEL } from "../lib/labels";

interface Props {
  startAnalysis: (url: string) => Promise<Job>;
  onStarted: (job: Job) => void;
  onDemo: () => void;
  /** 접근 코드를 저장한 횟수. 코드가 없어 막혔던 요청은 저장하면 이어서 보낸다. */
  unlocks?: number;
  /** 예시 리포트의 글자 수와 정답 항목. 둘 다 주면 "사람이 보는 값 / 에이전트가 받는 값" 표를 보여준다. */
  example?: TextMetrics | null;
  exampleFacts?: readonly FactView[];
}

const STEPS = [
  {
    title: "읽기 진단",
    body: "화면에 보이는 글자가 원본 HTML, 마크다운 변환, 길이 제한을 거치며 어디서 사라지는지 찾습니다.",
  },
  {
    title: "에이전트 측정",
    body: "에이전트가 가격·배송·스펙을 맞히는지(인지 정확도), 실제 검색 결과 속에서 이 상품을 추천하는지(채택률) 잽니다.",
  },
  {
    title: "개선과 재측정",
    body: "가격·스펙 같은 사실은 그대로 두고 표현만 고친 사본을 같은 조건으로 다시 재서 효과를 보여줍니다.",
  },
] as const;

/** 서버가 다시 검사하므로 여기서는 형식만 본다 (http/https). */
export function checkUrl(value: string): string | null {
  const trimmed = value.trim();
  if (!trimmed) return "상품 상세페이지 URL을 입력하세요.";
  let parsed: URL;
  try {
    parsed = new URL(trimmed);
  } catch {
    return "URL 형식이 올바르지 않습니다. https://로 시작하는 전체 주소를 입력하세요.";
  }
  if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
    return "http 또는 https 주소만 분석할 수 있습니다.";
  }
  return null;
}

interface FormProps {
  url: string;
  error: string | null;
  submitting: boolean;
  onChange: (url: string) => void;
  onSubmit: (event: FormEvent) => void;
}

function UrlForm({ url, error, submitting, onChange, onSubmit }: FormProps) {
  return (
    <form className="submit-form" onSubmit={onSubmit} noValidate>
      <label htmlFor="url-input">상품 상세페이지 URL</label>
      <div className="input-row">
        <input
          id="url-input"
          type="url"
          inputMode="url"
          autoComplete="url"
          placeholder="https://shop.example.com/products/123"
          value={url}
          onChange={(event) => onChange(event.target.value)}
          disabled={submitting}
          aria-invalid={error !== null}
          aria-describedby={error ? "url-error url-limits" : "url-limits"}
        />
        <button type="submit" className="primary" disabled={submitting}>
          {submitting ? "요청 중…" : "분석 시작"}
        </button>
      </div>
      {error && (
        <p id="url-error" className="alert alert-error" role="alert">
          {error}
        </p>
      )}
      <p id="url-limits" className="submit-limits">
        쿠팡·아마존·G마켓처럼 자동화 접속을 막는 쇼핑몰은 페이지를 받지 못해 분석이 불가능할 수 있습니다. 로그인이
        필요한 페이지나 상품 상세페이지가 아닌 주소(목록·검색 화면)도 상품 정보를 읽을 수 없어 분석되지 않습니다.
      </p>
    </form>
  );
}

function DemoLink({ onDemo, children }: { onDemo: () => void; children: string }) {
  const open = (event: MouseEvent) => {
    event.preventDefault();
    onDemo();
  };
  return (
    <a href="?demo=1" onClick={open}>
      {children}
    </a>
  );
}

/** 값이 에이전트가 읽는 글자(마지막 단계)에 남아 있는지. */
function reachesAgent(view: FactView): boolean {
  return view.reach?.[view.reach.length - 1] === true;
}

/** 빗금 띠의 폭: 가려진 값의 글자 수만큼 (너무 길면 자른다). */
function hatchWidth(value: string): string {
  return `${Math.min(Math.max(value.length, 2), 9)}em`;
}

function ExampleSheet({ facts }: { facts: readonly FactView[] }) {
  return (
    <table className="sheet-table">
      <thead>
        <tr>
          <th scope="col">
            <span className="sr-only">정답 항목</span>
          </th>
          <th scope="col">사람이 보는 화면</th>
          <th scope="col">에이전트가 받는 글</th>
        </tr>
      </thead>
      <tbody>
        {facts.map((view) => (
          <tr key={view.key}>
            <th scope="row">{view.label}</th>
            <td>{view.expected}</td>
            <td>
              {reachesAgent(view) ? (
                view.expected
              ) : (
                <span className="sheet-lost">
                  <span className="sheet-hatch" style={{ width: hatchWidth(view.expected ?? "") }} aria-hidden="true" />
                  <span className="sr-only">닿지 않음:</span>
                  <span className="sheet-cause">{view.cause ? CAUSE_LABEL[view.cause] : "전달 안 됨"}</span>
                </span>
              )}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export function SubmitPage({ startAnalysis, onStarted, onDemo, unlocks = 0, example, exampleFacts }: Props) {
  const [url, setUrl] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const facts = (exampleFacts ?? []).filter((view) => view.expected && view.reach);
  const lost = facts.filter((view) => !reachesAgent(view)).length;

  // 접근 코드가 없어(401) 막힌 요청. 코드를 저장하면 한 번 이어서 보낸다.
  const blockedByCode = useRef(false);

  const send = async () => {
    const invalid = checkUrl(url);
    if (invalid) {
      setError(invalid);
      return;
    }
    setError(null);
    setSubmitting(true);
    try {
      onStarted(await startAnalysis(url.trim()));
    } catch (exc) {
      blockedByCode.current = exc instanceof ApiError && exc.status === 401;
      setError(exc instanceof Error ? exc.message : String(exc));
      setSubmitting(false);
    }
  };
  const sendRef = useRef(send);
  sendRef.current = send;

  useEffect(() => {
    if (!blockedByCode.current) return;
    blockedByCode.current = false;
    void sendRef.current();
  }, [unlocks]);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    void send();
  };

  return (
    <section className="submit">
      <div className="submit-main">
        <h1>AI 에이전트는 이 상품 페이지를 얼마나 읽을까요</h1>
        <p className="submit-lede">
          상품 상세페이지 주소를 넣으면 에이전트가 실제로 받는 글자를 재현해, 무엇을 읽지 못하고 그래서 추천에서
          얼마나 밀리는지, 고치면 얼마나 나아지는지 보여줍니다.
        </p>
        <UrlForm url={url} error={error} submitting={submitting} onChange={setUrl} onSubmit={submit} />
      </div>

      {example && facts.length > 0 && (
        <figure className="submit-figure">
          <ExampleSheet facts={facts} />
          <figcaption>
            예시 상품 페이지입니다. 화면에 보이는 {formatChars(example.rendered_text_chars)} 가운데 에이전트가 읽는 글자는{" "}
            {formatChars(example.webfetch_chars)}이고, 빗금 친 {lost}개 항목은 에이전트에게 닿지 않습니다.{" "}
            <DemoLink onDemo={onDemo}>예시 리포트 보기</DemoLink>
          </figcaption>
        </figure>
      )}

      <ol className="submit-steps">
        {STEPS.map((step) => (
          <li key={step.title}>
            <h2>{step.title}</h2>
            <p>{step.body}</p>
          </li>
        ))}
      </ol>
    </section>
  );
}
