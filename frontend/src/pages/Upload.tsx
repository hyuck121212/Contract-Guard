import { useEffect, useRef, useState } from "react";
import { ArrowDown, ArrowUp, Camera, FileText, Trash2, Upload as Up } from "lucide-react";
import { api, go, remember } from "../api";
import { ErrorBox } from "../ui";
import { TYPES } from "./Home";

type Item = { id: number; file: File; url: string | null };
let seq = 0;

/** 여러 장을 골라 순서를 맞춘다. onReady가 있으면(비교 화면) 업로드한 문서 번호를 넘겨준다. */
export default function Upload({ type: initial, onReady }: { type: string; onReady?: (id: string) => void }) {
  const [items, setItems] = useState<Item[]>([]);
  const [type, setType] = useState(TYPES.some((t) => t.key === initial) ? initial : "");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [over, setOver] = useState(false);
  const pick = useRef<HTMLInputElement>(null),
    cam = useRef<HTMLInputElement>(null),
    all = useRef<Item[]>([]);
  all.current = items;
  useEffect(() => () => all.current.forEach((i) => i.url && URL.revokeObjectURL(i.url)), []);

  const add = (fs: FileList | null) => {
    if (!fs?.length) return;
    const ok: Item[] = [],
      bad: string[] = [];
    for (const f of fs) {
      if (!/^(image\/(jpeg|png|webp)|application\/pdf)$/.test(f.type))
        bad.push(`${f.name}: JPG, PNG, WebP, PDF만 읽을 수 있습니다.`);
      else if (f.size > 20 * 2 ** 20) bad.push(`${f.name}: 파일 하나는 20MB까지 올릴 수 있습니다.`);
      else ok.push({ id: ++seq, file: f, url: f.type.startsWith("image/") ? URL.createObjectURL(f) : null });
    }
    if (items.length + ok.length > 20) bad.push("한 번에 20개까지 올릴 수 있습니다.");
    setErr(bad.join(" "));
    setItems((x) => [...x, ...ok].slice(0, 20));
  };
  const move = (i: number, d: number) =>
    setItems((x) => {
      const y = [...x];
      [y[i], y[i + d]] = [y[i + d], y[i]];
      return y;
    });
  const start = async () => {
    setBusy(true);
    setErr("");
    try {
      const { id } = await api.upload(
        items.map((i) => i.file),
        type,
      );
      remember({ id, name: items[0].file.name + (items.length > 1 ? ` 외 ${items.length - 1}개` : "") });
      onReady ? onReady(id) : go(`/doc/${id}`);
    } catch (e: any) {
      setErr(e.message);
      setBusy(false);
    }
  };
  return (
    <div className={onReady ? "upload embed" : "page upload"}>
      {!onReady && (
        <>
          <h1>계약서 올리기</h1>
          <p className="sub">
            여러 장이면 모두 올린 뒤 쪽 순서를 맞춰 주세요. 문서는 분석이 끝나고 1시간 동안 쓰지 않으면 메모리에서
            지워집니다.
          </p>
        </>
      )}
      <label className="field-row">
        계약 유형
        <select value={type} onChange={(e) => setType(e.target.value)}>
          {TYPES.map((t) => (
            <option key={t.key} value={t.key}>
              {t.key ? t.name : "자동으로 찾기"}
            </option>
          ))}
        </select>
      </label>
      <div
        className={`drop${over ? " over" : ""}`}
        onDragOver={(e) => {
          e.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setOver(false);
          add(e.dataTransfer.files);
        }}
      >
        <p>사진이나 PDF를 여기에 놓거나 선택하세요.</p>
        <div className="row">
          <button className="btn" onClick={() => pick.current!.click()}>
            <Up size={18} aria-hidden />
            파일 선택
          </button>
          <button className="btn ghost camera" onClick={() => cam.current!.click()}>
            <Camera size={18} aria-hidden />
            카메라로 찍기
          </button>
        </div>
        <small>JPG, PNG, WebP, PDF · 파일당 20MB · 최대 30쪽</small>
        <input
          ref={pick}
          type="file"
          hidden
          multiple
          accept="image/jpeg,image/png,image/webp,application/pdf"
          aria-label="계약서 파일"
          onChange={(e) => {
            add(e.target.files);
            e.target.value = "";
          }}
        />
        <input
          ref={cam}
          type="file"
          hidden
          accept="image/*"
          capture="environment"
          aria-label="계약서 촬영"
          onChange={(e) => {
            add(e.target.files);
            e.target.value = "";
          }}
        />
      </div>
      {err && <ErrorBox>{err}</ErrorBox>}
      {items.length > 0 && (
        <ol className="files" aria-label="올릴 파일 순서">
          {items.map((x, i) => (
            <li key={x.id}>
              {x.url ? (
                <img src={x.url} alt="" />
              ) : (
                <span className="pdf">
                  <FileText size={26} aria-hidden />
                  PDF
                </span>
              )}
              <span className="fname">
                <b>{i + 1}번째</b>
                {x.file.name}
              </span>
              <span className="row tight">
                <button
                  className="icon"
                  disabled={i === 0}
                  onClick={() => move(i, -1)}
                  aria-label={`${x.file.name} 앞으로`}
                >
                  <ArrowUp size={18} />
                </button>
                <button
                  className="icon"
                  disabled={i === items.length - 1}
                  onClick={() => move(i, 1)}
                  aria-label={`${x.file.name} 뒤로`}
                >
                  <ArrowDown size={18} />
                </button>
                <button
                  className="icon"
                  onClick={() => {
                    x.url && URL.revokeObjectURL(x.url);
                    setItems(items.filter((y) => y !== x));
                  }}
                  aria-label={`${x.file.name} 빼기`}
                >
                  <Trash2 size={18} />
                </button>
              </span>
            </li>
          ))}
        </ol>
      )}
      <button className="btn big" disabled={!items.length || busy} onClick={start}>
        {busy ? "올리는 중…" : items.length ? `${items.length}개 파일 분석 시작` : "파일을 먼저 선택하세요"}
      </button>
    </div>
  );
}
