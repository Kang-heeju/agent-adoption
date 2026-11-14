import type { ReactNode } from "react";

interface Props {
  id: string;
  title: string;
  description?: string;
  /** 제목 옆에 놓는 조작부 (전후 전환 등) */
  controls?: ReactNode;
  children: ReactNode;
}

/** 탭 안의 한 구역: 제목, 설명, 내용. */
export function Section({ id, title, description, controls, children }: Props) {
  return (
    <section className="sect" aria-labelledby={`${id}-title`}>
      <div className="sect-head">
        <div className="sect-heading">
          <h2 id={`${id}-title`}>{title}</h2>
          {description && <p className="sect-desc">{description}</p>}
        </div>
        {controls && <div className="sect-controls">{controls}</div>}
      </div>
      {children}
    </section>
  );
}

export function NotMeasured({ reason }: { reason?: string }) {
  return <p className="not-measured">측정 안 됨{reason ? `: ${reason}` : ""}</p>;
}
