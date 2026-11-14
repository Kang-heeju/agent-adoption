// 리포트 화면의 상호작용 상태: 탭, 전후 보기, 원인 필터, 선택한 정답 항목.
import { useCallback, useMemo, useRef, useState } from "react";
import type { FactCause } from "../../api/analysisResult";
import type { Variant } from "../../lib/facts";

export type TabId = "overview" | "loss" | "accuracy" | "adoption" | "improvement";

export interface ReportUi {
  tab: TabId;
  /** 차트가 보여 주는 측정: 원본 또는 개선 후 (비교가 없으면 항상 원본) */
  variant: Variant;
  compared: boolean;
  cause: FactCause | null;
  selectedKey: string | null;
  /** 탭을 옮긴다. 원인 필터는 넘겨준 값으로 바꾸고, 없으면 푼다. */
  goTab: (tab: TabId, cause?: FactCause | null) => void;
  setVariant: (variant: Variant) => void;
  setCause: (cause: FactCause | null) => void;
  /** 정답 항목 상세를 연다. 같은 항목을 다시 고르거나 null이면 닫는다. */
  selectFact: (key: string | null) => void;
}

export function useReportUi(compared: boolean): ReportUi {
  const [tab, setTab] = useState<TabId>("overview");
  const [chosenVariant, setVariant] = useState<Variant>("before");
  const [cause, setCause] = useState<FactCause | null>(null);
  const [selectedKey, setSelectedKey] = useState<string | null>(null);
  const selected = useRef<string | null>(null);
  const opener = useRef<HTMLElement | null>(null);

  const goTab = useCallback((next: TabId, nextCause: FactCause | null = null) => {
    selected.current = null;
    setTab(next);
    setSelectedKey(null);
    setCause(nextCause);
  }, []);

  const selectFact = useCallback((key: string | null) => {
    const current = selected.current;
    const next = key === current ? null : key;
    if (next !== null && current === null && document.activeElement instanceof HTMLElement) {
      opener.current = document.activeElement;
    }
    selected.current = next;
    setSelectedKey(next);
    // 닫으면 상세를 연 버튼으로 포커스를 돌려준다.
    if (next === null && opener.current?.isConnected) opener.current.focus();
  }, []);

  return useMemo(
    () => ({
      tab,
      variant: compared ? chosenVariant : "before",
      compared,
      cause,
      selectedKey,
      goTab,
      setVariant,
      setCause,
      selectFact,
    }),
    [tab, compared, chosenVariant, cause, selectedKey, goTab, selectFact],
  );
}
