export type Difficulty = "easy" | "medium" | "hard";
export type VerdictCode = "AC" | "WA" | "TLE" | "MLE" | "OLE" | "RE" | "CE" | "IE";

export interface User {
  id: string;
  email: string;
  username: string;
  role: "user" | "admin";
  created_at: string;
}

export interface Language {
  key: string;
  display_name: string;
  monaco: string;
  template: string;
}

export interface ProblemSummary {
  slug: string;
  title: string;
  difficulty: Difficulty;
  tags: string[];
  solved: boolean;
  attempted: boolean;
  acceptance: number | null;
}

export interface Sample {
  input: string;
  expected: string;
  explanation: string | null;
}

export interface ProblemDetail extends ProblemSummary {
  id: number;
  statement_md: string;
  time_limit_ms: number;
  memory_limit_mb: number;
  checker: string;
  samples: Sample[];
  starter_code: Record<string, string>;
}

export interface TestResult {
  index: number;
  verdict: VerdictCode;
  time_ms: number;
  memory_kb: number;
  hidden: boolean;
  exit_code: number;
  message: string;
  stdout: string;
  stderr: string;
}

export interface Submission {
  id: string;
  problem_slug: string;
  problem_title: string;
  username: string;
  kind: "submit" | "run";
  language: string;
  status: "queued" | "compiling" | "running" | "done" | "failed";
  verdict: VerdictCode | null;
  passed: number;
  total: number;
  time_ms: number | null;
  memory_kb: number | null;
  compile_output: string | null;
  results: TestResult[];
  created_at: string;
  finished_at: string | null;
  source: string | null;
}

export type SubmissionListItem = Pick<
  Submission,
  "id" | "problem_slug" | "problem_title" | "kind" | "language" | "status" | "verdict" | "time_ms" | "memory_kb" | "created_at"
>;

export type JudgeEvent =
  | { type: "queued"; seq: number }
  | { type: "compiling"; seq: number }
  | { type: "compiled"; seq: number; ok: boolean; output: string }
  | { type: "running"; seq: number; index: number; total: number }
  | ({ type: "test_result"; seq: number } & TestResult)
  | {
      type: "done";
      seq: number;
      verdict: VerdictCode;
      passed?: number;
      total?: number;
      time_ms?: number;
      memory_kb?: number;
      compile_output?: string;
      result?: PlaygroundResult;
    }
  | { type: "error"; seq: number; message: string; verdict: "IE" }
  | { type: "snapshot"; seq?: number; submission: Submission };

export interface PlaygroundResult {
  verdict: VerdictCode;
  stdout: string;
  stderr: string;
  compile_output: string;
  time_ms: number;
  memory_kb: number;
  exit_code: number;
  stdout_truncated: boolean;
}

export interface LeaderboardRow {
  rank: number;
  username: string;
  solved: number;
  penalty: number;
}

export interface Profile {
  username: string;
  joined: string;
  solved: number;
  submissions: number;
  acceptance: number;
  rank: number | null;
  by_difficulty: Record<Difficulty, number>;
  languages: Record<string, number>;
  heatmap: { date: string; count: number }[];
  recent: SubmissionListItem[];
}

export const VERDICT_META: Record<VerdictCode, { label: string; tone: "success" | "danger" | "warning" }> = {
  AC: { label: "Accepted", tone: "success" },
  WA: { label: "Wrong Answer", tone: "danger" },
  TLE: { label: "Time Limit Exceeded", tone: "warning" },
  MLE: { label: "Memory Limit Exceeded", tone: "warning" },
  OLE: { label: "Output Limit Exceeded", tone: "warning" },
  RE: { label: "Runtime Error", tone: "danger" },
  CE: { label: "Compile Error", tone: "danger" },
  IE: { label: "Internal Error", tone: "warning" },
};
