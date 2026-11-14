import type { AnalysisResult } from "../../../api/types";
import type { FactView } from "../../../lib/facts";
import type { ReportUi } from "../reportUi";

export interface TabProps {
  result: AnalysisResult;
  views: readonly FactView[];
  ui: ReportUi;
}
