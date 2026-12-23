import { useEffect, useState } from "react";
import { Trash2 } from "lucide-react";
import { DEMO, api } from "../api";
import type { Saved } from "../types";
import { Badge, Dialog, ErrorBox } from "../ui";

export default function SavedPage() {
  const [xs, setXs] = useState<Saved[] | null>(null);
  const [err, setErr] = useState(""),
    [del, setDel] = useState<Saved | null>(null);
  const load = () => {
    api
      .saved()
      .then(setXs)
      .catch((e) => setErr(e.message));
  };
  useEffect(load, []);
  return (
    <div className="page">
      <h1>저장한 결과</h1>
      <p className="sub">직접 저장한 검토 결과만 이 컴퓨터에 남아 있습니다. 계약서 사진은 저장하지 않습니다.</p>
      {err && <ErrorBox retry={load}>{err}</ErrorBox>}
      {xs?.length === 0 && (
        <p className="empty">
          {DEMO
            ? "체험판에서는 결과를 저장하지 않습니다."
            : "저장한 결과가 없습니다. 검토 화면의 ‘보고서’에서 저장할 수 있습니다."}
        </p>
      )}
      <ul className="saved">
        {xs?.map((s) => (
          <li key={s.id}>
            <details>
              <summary>
                <b>{s.name}</b>
                <span>
                  {new Date(s.created * 1000).toLocaleString("ko-KR", { dateStyle: "medium", timeStyle: "short" })} ·{" "}
                  {s.report.type_label} · 확인 필요 {s.report.summary.needs_confirmation}건
                  {s.report.masked && " · 개인정보 가림"}
                </span>
              </summary>
              <h3>추출한 내용</h3>
              <div className="table">
                <table>
                  <tbody>
                    {s.report.fields.map((f: any) => (
                      <tr key={f.key}>
                        <th scope="row">{f.label}</th>
                        <td>{f.raw}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <h3>검토 결과</h3>
              <ul className="cross">
                {s.report.findings
                  .filter((f: any) => f.status !== "consistent")
                  .map((f: any) => (
                    <li key={f.id}>
                      <Badge s={f.status} />
                      <b>{f.title}</b>
                      {f.evidence[0] && (
                        <div className="quote">
                          <q>{f.evidence[0].quote}</q>
                        </div>
                      )}
                      <p>{f.next_step}</p>
                    </li>
                  ))}
              </ul>
            </details>
            <button className="icon" onClick={() => setDel(s)} aria-label={`${s.name} 지우기`}>
              <Trash2 size={18} />
            </button>
          </li>
        ))}
      </ul>
      {del && (
        <Dialog title="저장한 결과를 지울까요?" onClose={() => setDel(null)}>
          <p>‘{del.name}’을(를) 이 컴퓨터에서 지웁니다. 되돌릴 수 없습니다.</p>
          <div className="row">
            <button
              className="btn danger"
              onClick={async () => {
                try {
                  await api.unsave(del.id);
                  setDel(null);
                  load();
                } catch (e: any) {
                  setErr(e.message);
                  setDel(null);
                }
              }}
            >
              지우기
            </button>
            <button className="btn ghost" onClick={() => setDel(null)}>
              취소
            </button>
          </div>
        </Dialog>
      )}
    </div>
  );
}
