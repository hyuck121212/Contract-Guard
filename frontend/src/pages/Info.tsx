import { useEffect, useState } from "react";
import { ExternalLink } from "lucide-react";
import { api } from "../api";
import { ErrorBox } from "../ui";

type Section = {
  id: string;
  title: string;
  note?: string;
  columns: string[];
  rows: (string | number | null)[][];
  best?: number;
};
type SourceRow = {
  id: string;
  title: string;
  provider: string;
  url: string;
  kind: string;
  license: string;
  effective_from: string | null;
  published_at: string | null;
  status: string;
};

function Table({ s }: { s: Section }) {
  return (
    <section>
      <h3>{s.title}</h3>
      {s.note && <p className="sub">{s.note}</p>}
      <div className="table" tabIndex={0} role="group" aria-label={s.title}>
        <table>
          <thead>
            <tr>
              {s.columns.map((c) => (
                <th scope="col" key={c}>
                  {c}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {s.rows.map((r, i) => (
              <tr key={i} className={i === s.best ? "best" : ""}>
                {r.map((v, k) =>
                  k ? (
                    <td key={k}>{v ?? "-"}</td>
                  ) : (
                    <th scope="row" key={k}>
                      {v}
                      {i === s.best && <span className="tag">서비스 적용</span>}
                    </th>
                  ),
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

export default function Info() {
  const [src, setSrc] = useState<{ meta: any; items: SourceRow[] } | null>(null);
  const [m, setM] = useState<{ sections?: Section[]; limits?: string[]; measured_on?: string }>({});
  const [err, setErr] = useState(""),
    [q, setQ] = useState("");
  useEffect(() => {
    Promise.all([api.sources(), api.models()])
      .then(([a, b]) => {
        setSrc(a);
        setM(b);
      })
      .catch((e) => setErr(e.message));
  }, []);
  const hit = (r: SourceRow) => !q || (r.title + r.provider).includes(q.trim());
  const laws = src?.items.filter((r) => r.kind !== "form" && hit(r)) ?? [],
    forms = src?.items.filter((r) => r.kind === "form" && r.status === "fetched" && hit(r)) ?? [];
  const list = (xs: SourceRow[]) => (
    <ul className="srcs">
      {xs.map((r) => (
        <li key={r.id}>
          <a href={r.url} target="_blank" rel="noreferrer">
            {r.title}
            <ExternalLink size={13} aria-hidden />
          </a>
          <small>
            {r.provider} · {r.effective_from ? `시행 ${r.effective_from}` : `게시 ${r.published_at ?? "미상"}`}
          </small>
        </li>
      ))}
    </ul>
  );
  return (
    <div className="page info">
      <h1>근거와 성능</h1>
      {err && <ErrorBox>{err}</ErrorBox>}
      <h2>모델 비교</h2>
      {m.measured_on && <p className="sub">{m.measured_on}</p>}
      {m.sections?.map((s) => (
        <Table key={s.id} s={s} />
      ))}
      {!m.sections && <p className="empty">측정 결과 파일이 없습니다.</p>}
      {m.limits && (
        <>
          <h3>성능 수치를 읽을 때 알아둘 점</h3>
          <ul className="limits">
            {m.limits.map((l) => (
              <li key={l}>{l}</li>
            ))}
          </ul>
        </>
      )}
      <h2>보관 중인 공식 자료</h2>
      {src && (
        <p className="sub">
          {src.meta.as_of} 기준으로 시행 중인 법령 {src.meta.laws}개, 조문 {src.meta.articles.toLocaleString("ko-KR")}
          개와 표준계약서 서식 {src.meta.forms}개입니다. 법령은 이후 바뀔 수 있으니 링크에서 현재 내용을 확인하세요.
        </p>
      )}
      <label className="field-row">
        자료 찾기
        <input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="예: 임대차, 하도급" />
      </label>
      <h3>
        법령 <span className="count">{laws.length}</span>
      </h3>
      {list(laws)}
      <h3>
        표준계약서 서식 <span className="count">{forms.length}</span>
      </h3>
      {list(forms.slice(0, q ? 200 : 20))}
      {!q && forms.length > 20 && <p className="sub">20개만 표시했습니다. 나머지는 위에서 검색하세요.</p>}
    </div>
  );
}
