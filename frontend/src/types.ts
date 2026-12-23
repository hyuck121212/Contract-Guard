export type Box = { x: number; y: number; w: number; h: number };
export type Status = "needs_confirmation" | "missing" | "external_required" | "consistent" | "not_applicable";
export type Source = {
  law: string;
  article: string;
  title: string;
  quote: string;
  effective_from: string;
  checked_at?: string;
  url: string;
  found_by?: string;
};
export type Evidence = { page: number; quote: string; boxes: Box[]; label: string };
export type Finding = {
  id: string;
  status: Status;
  severity: "high" | "medium" | "low";
  category: string;
  title: string;
  explanation: string;
  next_step: string;
  question: string;
  evidence: Evidence[];
  sources: Source[];
  applies_when: string;
  confidence?: number | null;
  detected_by?: string;
};
export type Field = {
  key: string;
  label: string;
  raw: string;
  value: string | number | null;
  confidence: number;
  source: string;
  page: number;
  boxes: Box[];
  context: string[];
  review: string[];
  status: string;
  edited: boolean;
  mismatch: boolean;
};
export type Line = {
  id: number;
  page: number;
  text: string;
  conf: number;
  boxes: Box[];
  digit_conflict: boolean;
  separator_fixed?: boolean;
  edited?: boolean;
  original?: string;
};
export type Page = {
  page: number;
  width: number;
  height: number;
  quality: { warnings: string[]; mean_conf: number; note?: string; readable: boolean };
  source: string;
  file: string;
};
export type Check = {
  id: string;
  text: string;
  done: boolean;
  link: { name: string; url: string } | null;
  sources: Source[];
};
export type Doc = {
  id: string;
  state: "running" | "done" | "failed";
  progress: [number, number];
  error: string | null;
  synthetic: boolean;
  title: string | null;
  expires_in: number;
  files: string[];
  type: string;
  type_confirmed: boolean;
  auto_type: string;
  auto_confidence: number;
  expected_fields: { key: string; label: string }[];
  pages: Page[];
  lines: Line[];
  fields: Field[];
  findings: Finding[];
  checklist: Check[];
  summary: {
    needs_confirmation: number;
    missing: number;
    external_required: number;
    consistent: number;
    checks_run: number;
    unread_pages?: number[];
  };
  pii: { page: number; kind: string; boxes: Box[] }[];
  timing: { ocr_s?: number; analyze_s?: number };
  demo_questions?: string[];
};
export type Answer = {
  kind: string;
  answer: string;
  citations: Evidence[];
  sources: Source[];
  suggestions: string[];
  notice?: string;
};
export type Sample = {
  id: string;
  type: string;
  title: string;
  description: string;
  files: string[];
  condition: string;
};
export type TypeItem = { key: string; label: string };
type Ref = { page: number; text: string; boxes: Box[]; attention?: string } | null;
export type Comparison = {
  changes: {
    kind: "changed" | "added" | "removed";
    before: Ref;
    after: Ref;
    diff: [string, string][];
    numbers_changed: boolean;
  }[];
  fields: { key: string; label: string; before: string | null; after: string | null }[];
  matched_ratio: number;
  warnings: string[];
  counts: Record<string, number>;
};
export type Cross = {
  checks: { id: string; status: Status; title: string; explanation: string; next_step: string; evidence: Evidence[] }[];
  warnings: string[];
};
export type Saved = { id: string; name: string; created: number; report: any };
export type Highlight = { id: string; page: number; boxes: Box[]; label: string };
