import { useState, type FormEvent } from "react";
import { checkAccessCode } from "../api/accessCode";

/** 서버가 401로 답했을 때 띄우는 접근 코드 입력란. */
export function AccessGate({ onSave }: { onSave: (code: string) => void }) {
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const invalid = checkAccessCode(code);
    setError(invalid);
    if (!invalid) onSave(code.trim());
  };

  return (
    <section className="access-gate">
      <form className="submit-form" onSubmit={submit} noValidate>
        <label htmlFor="access-code">접근 코드</label>
        <p className="access-gate-note">
          이 서버는 접근 코드가 있어야 분석을 실행합니다. 받은 코드를 넣으면 이 브라우저에 저장됩니다.
        </p>
        <div className="input-row">
          <input
            id="access-code"
            type="password"
            autoComplete="off"
            value={code}
            onChange={(event) => setCode(event.target.value)}
            aria-invalid={error !== null}
            aria-describedby={error ? "access-code-error" : undefined}
          />
          <button type="submit" className="primary">
            코드 저장
          </button>
        </div>
        {error && (
          <p id="access-code-error" className="alert alert-error" role="alert">
            {error}
          </p>
        )}
      </form>
    </section>
  );
}
