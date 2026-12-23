import { useEffect, useState } from "react";
import {
  ArrowRight,
  Building2,
  FileQuestion,
  HandCoins,
  Home as HomeIcon,
  Laptop,
  Package,
  ShoppingBag,
  UserRound,
} from "lucide-react";
import { DEMO, api, go, remember } from "../api";
import type { Sample } from "../types";
import { ErrorBox } from "../ui";

export const TYPES = [
  { key: "lease", name: "전세·월세", hint: "보증금, 기간, 특약", Icon: HomeIcon },
  { key: "sale", name: "부동산 매매", hint: "대금, 잔금일, 권리관계", Icon: Building2 },
  { key: "labor", name: "근로·아르바이트", hint: "임금, 근로시간, 휴게", Icon: UserRound },
  { key: "service", name: "용역·외주", hint: "대금, 수정 범위, 저작권", Icon: Laptop },
  { key: "consumer", name: "구독·소비자 거래", hint: "환불, 자동 갱신, 위약금", Icon: ShoppingBag },
  { key: "goods", name: "개인 간 물품 거래", hint: "상태, 인도, 하자", Icon: Package },
  { key: "loan", name: "금전 차용", hint: "원금, 이자율, 변제일", Icon: HandCoins },
  { key: "", name: "잘 모르겠어요", hint: "문서를 읽고 유형을 찾습니다", Icon: FileQuestion },
];

export default function Home() {
  const [samples, setSamples] = useState<Sample[]>([]);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState("");
  const load = () => {
    setErr("");
    api
      .samples()
      .then(setSamples)
      .catch((e) => setErr(e.message));
  };
  useEffect(load, []);
  const open = async (s: Sample) => {
    setBusy(s.id);
    setErr("");
    try {
      const { id } = await api.openSample(s.id);
      remember({ id, name: `${s.title} (가상)` });
      go(`/doc/${id}`);
    } catch (e: any) {
      setErr(e.message);
      setBusy("");
    }
  };
  return (
    <div className="page home">
      <section className="hero">
        <h1>
          서명하기 전에,
          <br />
          다시 볼 문장을 찾아 드립니다.
        </h1>
        <p>
          계약서 사진이나 PDF를 읽어 금액과 날짜를 정리하고, 확인이 필요한 문구를 원문 위치와 법령 조문으로 보여 줍니다.
          문서는 이 컴퓨터 밖으로 나가지 않습니다.
        </p>
      </section>
      {!DEMO && (
        <section aria-labelledby="t1">
          <h2 id="t1">어떤 계약서인가요?</h2>
          <div className="types">
            {TYPES.map(({ key, name, hint, Icon }) => (
              <a key={key} href={`#/upload/${key}`}>
                <Icon size={24} aria-hidden />
                <span>
                  <b>{name}</b>
                  <small>{hint}</small>
                </span>
                <ArrowRight size={18} aria-hidden />
              </a>
            ))}
          </div>
        </section>
      )}
      <section aria-labelledby="t2">
        <h2 id="t2">가상 계약서로 먼저 살펴보기</h2>
        <p className="sub">모두 연습용으로 만든 문서입니다. 등장하는 이름, 주소, 금액은 실제가 아닙니다.</p>
        {err && <ErrorBox retry={load}>{err}</ErrorBox>}
        <ul className="samples">
          {samples.map((s) => (
            <li key={s.id}>
              <button onClick={() => open(s)} disabled={!!busy}>
                <b>{s.title}</b>
                <span>{s.description}</span>
                <i>
                  {busy === s.id
                    ? "여는 중…"
                    : ({ photo: "촬영본", scan: "스캔본", clean: "선명한 문서" }[s.condition] ?? "가상 문서")}
                </i>
              </button>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
