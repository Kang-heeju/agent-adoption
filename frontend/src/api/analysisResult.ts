/* 자동 생성 파일: 직접 고치지 마세요. 원본은 agent-adoption/schema/analysis_result.schema.json, 생성은 `bun run gen:types`. */

export type SchemaVersion = string;
export type RunId = string;
export type Url = string;
export type CreatedAt = string;
export type SchemaVersion1 = string;
export type SnapshotId = string;
export type Url1 = string;
export type CollectedAt = string;
export type RequestedUrl = string;
export type FinalUrl = string | null;
export type Profile = string;
export type UserAgent = string;
export type StatusCode = number | null;
export type ContentType = string | null;
export type Encoding = string | null;
export type ElapsedMs = number | null;
export type BodyBytes = number;
export type Blocked = boolean;
export type BlockReason = string | null;
export type Error = string | null;
export type HtmlFile = string | null;
export type FinalUrl1 = string | null;
export type Title = string | null;
export type StatusCode1 = number | null;
export type TextChars = number;
export type ScrolledToBottom = boolean | null;
export type HtmlFile1 = string | null;
export type TextFile = string | null;
export type ScreenshotFile = string | null;
export type Error1 = string | null;
/**
 * How the web fetch view turns HTML into markdown.
 */
export type ExtractionMode = "main_content" | "full";
export type OriginalChars = number;
export type OutputChars = number;
export type Truncated = boolean;
export type MaxChars = number;
export type MarkdownFile = string | null;
export type Error2 = string | null;
export type Url2 = string;
export type StatusCode2 = number | null;
export type ContentType1 = string | null;
export type Found = boolean;
export type File = string | null;
export type Truncated1 = boolean;
export type Error3 = string | null;
export type Code = string;
/**
 * Web fetch stage where information gets lost (plan: 1. 정적 검사).
 */
export type Stage =
  | "blocked"
  | "js_dependent"
  | "lost_in_conversion"
  | "truncated"
  | "interpretation"
  | "lighthouse_like";
export type Severity = "info" | "warning" | "critical";
export type Message = string;
export type Evidence = string | null;
export type Recommendation = string | null;
export type Findings = StaticFinding[];
export type Code1 = string;
export type Label = string;
export type Passed = boolean | null;
export type Detail = string | null;
export type Checklist = ChecklistItem[];
export type RenderedTextChars = number | null;
export type RawTextChars = number;
export type ConvertedChars = number;
export type WebfetchChars = number;
export type FactKey = string;
export type InWebfetch = boolean;
export type InFullConversion = boolean;
export type InRawText = boolean;
export type InRawSource = boolean;
export type InRenderedText = boolean;
/**
 * Why one ground-truth fact does or does not reach the agent (plan: 원인 분류).
 */
export type FactCause =
  | "delivered"
  | "blocked"
  | "js_dependent"
  | "lost_in_conversion"
  | "truncated"
  | "image_only"
  | "not_found";
export type FactLocations = FactLocation[];
export type Url3 = string;
export type Key = string;
export type Label1 = string;
export type Value = string;
export type FactCategory = "name" | "price" | "shipping" | "option" | "spec" | "other";
export type Question = string;
export type FromImage = boolean;
export type Reviewed = boolean;
export type Facts = Fact[];
export type ExtractorModel = string | null;
export type Model = string;
export type Calls = number;
export type InputTokens = number;
export type OutputTokens = number;
export type CostUsd = number | null;
export type Model1 = string;
export type Trials = number;
export type FactKey1 = string;
export type Trial = number;
export type Question1 = string;
export type Expected = string;
export type Answered = string | null;
export type Correct = boolean;
export type Items = AccuracyItem[];
export type Accuracy = number | null;
export type Errors = string[];
export type Model2 = string;
export type Query = string;
export type Trials1 = number;
export type Selected = number;
export type Visited = number;
export type AdoptionRate = number | null;
export type VisitRate = number | null;
export type CiLow = number | null;
export type CiHigh = number | null;
export type Trial1 = number;
export type TargetPosition = number;
export type Opened = string[];
export type RecommendedUrl = string | null;
export type Adopted = boolean;
export type Visited1 = boolean;
export type Reason = string | null;
export type Calls1 = number;
export type Runs = AdoptionTrial[];
export type Errors1 = string[];
export type Adoption = AdoptionReport[];
export type Url4 = string;
export type SourceSnapshot = string;
export type Variant = string;
/**
 * One kind of presentation fix, chosen from static check results.
 */
export type FixType =
  "text_for_hidden" | "front_load" | "llm_summary" | "product_jsonld" | "meta_description";
export type Description = string;
export type FactKeys = string[];
export type InsertedChars = number;
export type Fixes = AppliedFix[];
export type Reason1 = string;
export type Skipped = SkippedFix[];
export type Passed1 = boolean;
export type AddedNumbers = string[];
export type RemovedNumbers = string[];
export type Injections = string[];
export type Hype = string[];
export type HiddenTexts = string[];
export type ChangedValues = string[];
export type WebfetchCharsBefore = number;
export type WebfetchCharsAfter = number;
export type Metric = string;
export type Query1 = string | null;
export type Pairs = number;
export type BeforeRate = number | null;
export type AfterRate = number | null;
export type Improved = number;
export type Worsened = number;
export type PValue = number | null;
export type Tests = PairedTest[];
export type Errors2 = string[];

export interface AnalysisResult {
  schema_version?: SchemaVersion;
  run_id: RunId;
  url: Url;
  created_at: CreatedAt;
  snapshot: PageSnapshot;
  static_check?: StaticCheckReport | null;
  ground_truth?: GroundTruth | null;
  baseline?: MeasurementSet | null;
  comparison?: Comparison | null;
  errors?: Errors2;
}
export interface PageSnapshot {
  schema_version?: SchemaVersion1;
  snapshot_id: SnapshotId;
  url: Url1;
  collected_at: CollectedAt;
  raw: RawFetchResult;
  rendered?: RenderResult | null;
  webfetch?: WebFetchView | null;
  robots_txt?: SiteFile | null;
  llms_txt?: SiteFile | null;
}
/**
 * Original HTML exactly as an AI agent's HTTP GET receives it (no JavaScript).
 */
export interface RawFetchResult {
  requested_url: RequestedUrl;
  final_url?: FinalUrl;
  profile: Profile;
  user_agent: UserAgent;
  status_code?: StatusCode;
  content_type?: ContentType;
  encoding?: Encoding;
  elapsed_ms?: ElapsedMs;
  body_bytes?: BodyBytes;
  blocked?: Blocked;
  block_reason?: BlockReason;
  error?: Error;
  html_file?: HtmlFile;
}
/**
 * Page as a human sees it in a browser. Used for diagnosis and ground truth only.
 */
export interface RenderResult {
  final_url?: FinalUrl1;
  title?: Title;
  status_code?: StatusCode1;
  text_chars?: TextChars;
  scrolled_to_bottom?: ScrolledToBottom;
  html_file?: HtmlFile1;
  text_file?: TextFile;
  screenshot_file?: ScreenshotFile;
  error?: Error1;
}
/**
 * Markdown the agent would read: main content -> markdown -> length limit.
 *
 * It is converted from whatever the agent received, even a block or error page,
 * so check `PageSnapshot.has_agent_view` before using it as measurement input.
 */
export interface WebFetchView {
  mode: ExtractionMode;
  used_mode: ExtractionMode;
  original_chars: OriginalChars;
  output_chars: OutputChars;
  truncated: Truncated;
  max_chars: MaxChars;
  markdown_file?: MarkdownFile;
  error?: Error2;
}
/**
 * A file at the site root that agents consult (robots.txt, llms.txt).
 *
 * Fetched with the same AI profile as the page. A 404 is not an error: it just
 * means the site has no such file.
 */
export interface SiteFile {
  url: Url2;
  status_code?: StatusCode2;
  content_type?: ContentType1;
  found?: Found;
  file?: File;
  truncated?: Truncated1;
  error?: Error3;
}
export interface StaticCheckReport {
  findings?: Findings;
  checklist?: Checklist;
  metrics?: TextMetrics | null;
  fact_locations?: FactLocations;
}
export interface StaticFinding {
  code: Code;
  stage: Stage;
  severity: Severity;
  message: Message;
  evidence?: Evidence;
  recommendation?: Recommendation;
}
/**
 * One Lighthouse-like check, judged on what the agent receives (the raw HTML).
 */
export interface ChecklistItem {
  code: Code1;
  label: Label;
  passed: Passed;
  detail?: Detail;
}
/**
 * How much text survives each step on the way to the agent (characters).
 */
export interface TextMetrics {
  rendered_text_chars?: RenderedTextChars;
  raw_text_chars: RawTextChars;
  converted_chars: ConvertedChars;
  webfetch_chars: WebfetchChars;
}
/**
 * Where one fact's value can be found along the way to the agent.
 */
export interface FactLocation {
  fact_key: FactKey;
  in_webfetch: InWebfetch;
  in_full_conversion: InFullConversion;
  in_raw_text: InRawText;
  in_raw_source: InRawSource;
  in_rendered_text: InRenderedText;
  cause: FactCause;
}
export interface GroundTruth {
  url: Url3;
  facts?: Facts;
  extractor_model?: ExtractorModel;
  usage?: LlmUsage | null;
}
/**
 * One item, e.g. key='sale_price', label='판매가', value='16,990원'.
 *
 * `value` is written as on the page, unit included, so it can be found in text.
 */
export interface Fact {
  key: Key;
  label: Label1;
  value: Value;
  category: FactCategory;
  question: Question;
  from_image?: FromImage;
  reviewed?: Reviewed;
}
export interface LlmUsage {
  model: Model;
  calls?: Calls;
  input_tokens: InputTokens;
  output_tokens: OutputTokens;
  cost_usd?: CostUsd;
}
export interface MeasurementSet {
  accuracy?: AccuracyReport | null;
  adoption?: Adoption;
}
/**
 * Answers from the web fetch output only, graded against the ground truth.
 */
export interface AccuracyReport {
  model: Model1;
  trials: Trials;
  items?: Items;
  accuracy: Accuracy;
  usage?: LlmUsage | null;
  errors?: Errors;
}
export interface AccuracyItem {
  fact_key: FactKey1;
  trial?: Trial;
  question: Question1;
  expected: Expected;
  answered?: Answered;
  correct: Correct;
  cause?: FactCause | null;
}
/**
 * Competition against frozen real search results for one query (week 3).
 */
export interface AdoptionReport {
  model: Model2;
  query: Query;
  trials: Trials1;
  selected: Selected;
  visited: Visited;
  adoption_rate: AdoptionRate;
  visit_rate: VisitRate;
  ci_low?: CiLow;
  ci_high?: CiHigh;
  runs?: Runs;
  usage?: LlmUsage | null;
  errors?: Errors1;
}
/**
 * One shopping run: which results the agent opened and which one it recommended.
 */
export interface AdoptionTrial {
  trial: Trial1;
  target_position: TargetPosition;
  opened?: Opened;
  recommended_url?: RecommendedUrl;
  adopted: Adopted;
  visited: Visited1;
  reason?: Reason;
  calls?: Calls1;
}
/**
 * The same measurements on the original and the improved copy, paired.
 */
export interface Comparison {
  before: MeasurementSet;
  after: MeasurementSet;
  improvement: Improvement;
  tests?: Tests;
}
/**
 * An improved copy of one snapshot (raw HTML edited, web fetch view rebuilt).
 */
export interface Improvement {
  url: Url4;
  source_snapshot: SourceSnapshot;
  variant: Variant;
  fixes?: Fixes;
  skipped?: Skipped;
  invariance: InvarianceReport;
  webfetch_chars_before: WebfetchCharsBefore;
  webfetch_chars_after: WebfetchCharsAfter;
  usage?: LlmUsage | null;
}
export interface AppliedFix {
  fix_type: FixType;
  description: Description;
  fact_keys?: FactKeys;
  inserted_chars?: InsertedChars;
}
export interface SkippedFix {
  fix_type: FixType;
  reason: Reason1;
}
/**
 * Did the edit keep every fact? Any finding fails the improved copy.
 */
export interface InvarianceReport {
  passed: Passed1;
  added_numbers?: AddedNumbers;
  removed_numbers?: RemovedNumbers;
  injections?: Injections;
  hype?: Hype;
  hidden_texts?: HiddenTexts;
  changed_values?: ChangedValues;
}
/**
 * Before/after on the same items and trials: exact McNemar test on the flips.
 */
export interface PairedTest {
  metric: Metric;
  query?: Query1;
  pairs: Pairs;
  before_rate: BeforeRate;
  after_rate: AfterRate;
  improved: Improved;
  worsened: Worsened;
  p_value: PValue;
}
