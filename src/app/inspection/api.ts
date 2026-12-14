export type Category = {
  category: string;
  name: string;
  code: string;
  guide: string;
  refs: string[];
};
export type Phase = {
  label: string;
  color: string;
  guide: string;
  percent: number;
  pixels: number;
};
export type Step = { key: string; label: string; ms: number };
export const labels = {
  normal: "정상",
  anomaly: "이상",
  review: "재검 요청",
  test: "물성시험 요청",
  complete: "검토 완료",
};
export type Verdict = keyof typeof labels;
export type Inspection = {
  id: string;
  category: string;
  name: string;
  path: "vision" | "mllm";
  filename: string;
  model: string;
  width: number;
  height: number;
  manual: boolean;
  detected: string | null;
  suggestion?: Verdict;
  reason?: string;
  routing?: { alloyDistance: number; productDistance: number; limit: number };
  phases?: Phase[];
  code?: string;
  guide?: string;
  refs?: string[];
  steps: Step[];
  elapsed: number;
};
export type RecordItem = Inspection & {
  imported?: boolean;
  number: string;
  approved: string;
  verdict: Verdict;
  checks: string[];
  note: string;
};
export type Setup = {
  categories: Category[];
  records: RecordItem[];
  checks: string[];
  ready: boolean;
  model: string;
  secured: boolean;
};
export type EventData =
  | { kind: "stage"; step: Step; data?: Inspection }
  | { kind: "token"; text: string }
  | { kind: "result"; data: Inspection }
  | { kind: "error"; error: string };
export type Review = {
  confirmed: boolean;
  verdict?: Verdict;
  checks: string[];
  note: string;
};

async function checked(r: Response) {
  if (r.status === 401) {
    window.dispatchEvent(new Event("phasera:expired"));
    throw new Error("접속 시간이 만료되었습니다.");
  }
  if (r.status === 429)
    throw new Error(
      "처리할 수 있는 요청 수를 초과했습니다. 잠시 후 다시 시도하세요.",
    );
  if (!r.ok) {
    const res = await r.json().catch(() => null);
    throw new Error(
      typeof res?.detail === "string"
        ? res.detail
        : r.status === 413
          ? "20MB 이하의 이미지를 선택하세요."
          : "검사 서버에 연결할 수 없습니다. 실행 상태를 확인하세요.",
    );
  }
  return r;
}

export const media = (id: string, kind = "photo") =>
  "/api/image/" + id + "/" + kind;
export async function originalFile(record: RecordItem, signal: AbortSignal) {
  const resp = await checked(
    await fetch(media(record.id), { cache: "no-store", signal }),
  );
  return new File([await resp.blob()], record.filename, { type: "image/png" });
}
export async function init(): Promise<Setup> {
  return (await checked(await fetch("/api/start"))).json();
}
export async function approve(id: string, review: Review): Promise<RecordItem> {
  return (
    await checked(
      await fetch("/api/approve/" + id, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Phasera": "inspection",
        },
        body: JSON.stringify(review),
      }),
    )
  ).json();
}
export async function inspect(
  file: File,
  category: string,
  signal: AbortSignal,
  update: (e: EventData) => void,
) {
  const form = new FormData();
  form.set("file", file);
  form.set("category", category);
  form.set("show_path", "true");
  const resp = await checked(
    await fetch("/api/analyze", {
      method: "POST",
      headers: { "X-Phasera": "inspection" },
      body: form,
      signal,
    }),
  );
  if (!resp.body) throw new Error("검사 응답이 없습니다.");
  const rd = resp.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "",
    ended = false;
  while (true) {
    const { value, done } = await rd.read();
    if (done) break;
    buffer += value;
    const lines = buffer.split("\n");
    buffer = lines.pop()!;
    for (const line of lines) {
      if (!line.trim()) continue;
      const ev: EventData = JSON.parse(line);
      if (ev.kind === "result" || ev.kind === "error") ended = true;
      update(ev);
    }
  }
  if (!ended && !signal.aborted)
    throw new Error("추론 연결이 종료됐습니다. 다시 검사하세요.");
}
