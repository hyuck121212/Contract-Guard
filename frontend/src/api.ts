import type { Answer, Comparison, Cross, Doc, Sample, Saved, TypeItem } from "./types";

export const DEMO = import.meta.env.MODE === "demo";
const BASE = import.meta.env.BASE_URL;

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let r: Response;
  try {
    r = await fetch(path, init);
  } catch {
    throw new ApiError(0, "검토 서버에 연결할 수 없습니다. 실행 창이 열려 있는지 확인해 주세요.");
  }
  if (!r.ok) {
    const d = await r.json().catch(() => null);
    throw new ApiError(
      r.status,
      typeof d?.detail === "string" ? d.detail : `요청을 처리하지 못했습니다 (${r.status}).`,
    );
  }
  return r.json();
}
const send = <T>(method: string, path: string, body?: unknown) =>
  call<T>(path, {
    method,
    headers: { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
// 정적 체험판은 실제 서버에서 미리 뽑아 둔 가상 문서 결과만 읽는다.
const demo = <T>(name: string) => call<T>(`${BASE}demo/${name}.json`);
const only = () => {
  throw new ApiError(
    0,
    "체험판에서는 미리 분석한 가상 문서만 볼 수 있습니다. 내 문서 검토와 수정은 컴퓨터에 설치해 실행하면 사용할 수 있습니다.",
  );
};

export const api = {
  types: () => (DEMO ? demo<TypeItem[]>("types") : call<TypeItem[]>("/api/types")),
  samples: () => (DEMO ? demo<Sample[]>("samples") : call<Sample[]>("/api/samples")),
  openSample: (id: string) => (DEMO ? Promise.resolve({ id }) : send<{ id: string }>("POST", `/api/samples/${id}`)),
  upload: async (files: File[], type: string) => {
    if (DEMO) return only();
    const f = new FormData();
    files.forEach((x) => f.append("files", x));
    f.append("type", type);
    return call<{ id: string }>("/api/documents", { method: "POST", body: f });
  },
  doc: (id: string) => (DEMO ? demo<Doc>(`doc-${encodeURIComponent(id)}`) : call<Doc>(`/api/documents/${id}`)),
  patch: async (id: string, body: unknown) => (DEMO ? only() : send<Doc>("PATCH", `/api/documents/${id}`, body)),
  remove: (id: string) => (DEMO ? Promise.resolve({}) : send("DELETE", `/api/documents/${id}`)),
  ask: async (id: string, question: string): Promise<Answer> => {
    if (!DEMO) return send<Answer>("POST", `/api/documents/${id}/ask`, { question });
    const a = (await demo<Record<string, Answer>>(`ask-${id}`))[question];
    return a ?? only();
  },
  compare: async (a: string, b: string) => {
    if (!DEMO) return call<Comparison>(`/api/compare?a=${a}&b=${b}`);
    if (a === "lease" && b === "lease_v2") return demo<Comparison>("compare");
    throw new ApiError(0, "체험판에서는 ‘전세·월세 계약서’와 ‘전세·월세 수정본’ 비교만 볼 수 있습니다.");
  },
  cross: async (a: string, b: string) => (DEMO ? only() : call<Cross>(`/api/crosscheck?a=${a}&b=${b}`)),
  save: async (id: string, name: string, mask: boolean) =>
    DEMO ? only() : send("POST", `/api/documents/${id}/save`, { name, mask }),
  saved: () => (DEMO ? Promise.resolve([] as Saved[]) : call<Saved[]>("/api/saved")),
  unsave: (id: string) => send("DELETE", `/api/saved/${id}`),
  sources: () => (DEMO ? demo<any>("sources") : call<any>("/api/sources")),
  models: () => (DEMO ? demo<any>("models") : call<any>("/api/models")),
  health: () => (DEMO ? demo<any>("health") : call<any>("/api/health")),
  pageUrl: (id: string, n: number, v = 0) =>
    DEMO ? `${BASE}demo/${id}-${n}.jpg` : `/api/documents/${id}/pages/${n}.jpg?v=${v}`,
  reportUrl: (id: string, fmt: "pdf" | "json", mask: boolean, include: string[]) =>
    DEMO
      ? `${BASE}demo/report-${id}.${fmt}`
      : `/api/documents/${id}/report.${fmt}?mask=${mask}&include=${include.join(",")}`,
};

// 이 탭에서 연 문서 목록. 내용은 담지 않고 임시 번호와 파일 이름만 둔다.
export type Opened = { id: string; name: string };
const KEY = "cg-opened";
export const opened = (): Opened[] => {
  try {
    return JSON.parse(sessionStorage.getItem(KEY) || "[]");
  } catch {
    return [];
  }
};
export const remember = (o: Opened) =>
  sessionStorage.setItem(KEY, JSON.stringify([o, ...opened().filter((x) => x.id !== o.id)].slice(0, 10)));
export const forget = (id: string) => sessionStorage.setItem(KEY, JSON.stringify(opened().filter((x) => x.id !== id)));
export const go = (path: string) => {
  location.hash = path;
};
