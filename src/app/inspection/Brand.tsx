import {
  Boxes,
  Grid2X2,
  LogOut,
  Cpu,
  LoaderCircle,
  CheckCircle,
  ScanLine,
  BookOpen,
  Check,
  Database,
  Plus,
  ClipboardCheck,
} from "lucide-react";
import { useEffect, useState } from "react";
import { Setup } from "./api";

export type Page = "home" | "inspect" | "knowledge";
export function Shell({
  page,
  setup,
  go,
  upload,
  children,
}: {
  page: Page;
  setup: Setup | null;
  go: (p: Page) => void;
  upload: () => void;
  children: React.ReactNode;
}) {
  const [warm, setWarm] = useState<"idle" | "pending" | "ready" | "failed">(
    "idle",
  );
  const [secs, setSecs] = useState(0);
  useEffect(() => {
    if (warm !== "pending" && warm !== "ready") return;
    const started = Date.now();
    const id = setInterval(() => {
      const t = Math.floor((Date.now() - started) / 1000);
      setSecs(t);
      if (warm === "ready" && t >= 150) setWarm("idle");
    }, 1000);
    return () => clearInterval(id);
  }, [warm]);
  async function prepareModel() {
    if (warm === "pending" || warm === "ready") return;
    setSecs(0);
    setWarm("pending");
    try {
      const response = await fetch("/api/prepare", {
        method: "POST",
        headers: { "X-Phasera": "inspection" },
      });
      if (response.status === 401) {
        window.dispatchEvent(new Event("phasera:expired"));
        return;
      }
      setWarm(response.ok ? "ready" : "failed");
      setSecs(0);
    } catch {
      setWarm("failed");
    }
  }
  const items = [
    ["home", "검사 목록", ClipboardCheck],

    ["knowledge", "기준 DB", BookOpen],
  ] as const;
  return (
    <div className="ps">
      <header className="topbar">
        <button className="brand" onClick={() => go("home")}>
          <span>
            <ScanLine size={24} />
          </span>
          Phasera
        </button>
        <span className="brand-caption">산업 품질검사</span>
        <div className="grow" />
        {setup?.secured && (
          <button
            className={"warmControl " + warm}
            disabled={warm === "ready" || warm === "pending"}
            title="GPU를 미리 실행합니다. 사용 시간에 따라 요금이 발생합니다."
            onClick={prepareModel}
          >
            {warm === "pending" ? (
              <LoaderCircle className="spin" />
            ) : warm === "ready" ? (
              <CheckCircle />
            ) : (
              <Cpu />
            )}
            {warm === "ready"
              ? "외관 모델 준비 완료"
              : warm === "pending"
                ? "모델 준비 중 · " + secs + "초"
                : warm === "failed"
                  ? "모델 준비 재시도"
                  : "외관 모델 준비"}
          </button>
        )}
        <button onClick={() => go("knowledge")} className="connection">
          <i className={setup ? "online" : ""} />
          {setup ? "검사 DB 연결됨" : "DB 연결 중"}
        </button>
        <span className="operator">
          <b>QC</b>검사 담당자
        </span>
        {setup?.secured && (
          <button
            className="icon"
            title="로그아웃"
            aria-label="로그아웃"
            onClick={async () => {
              await fetch("/api/logout", {
                method: "POST",
                headers: { "X-Phasera": "inspection" },
              });
              window.location.reload();
            }}
          >
            <LogOut />
          </button>
        )}
      </header>
      <aside className="rail">
        <button className="newSquare" onClick={upload} title="새 검사">
          <Plus />새 검사
        </button>
        {items.map(([key, label, Icon]) => (
          <button
            key={key}
            className={page === key ? "navActive" : ""}
            onClick={() => go(key)}
          >
            <Icon />
            {label}
          </button>
        ))}
      </aside>
      <main>{children}</main>
    </div>
  );
}
export function Knowledge({
  setup,
  go,
}: {
  setup: Setup;
  go: (p: Page) => void;
}) {
  return (
    <div className="canvas">
      <div className="headline">
        <div>
          <h1>검사 기준 DB</h1>
          <p>외관 검사에 사용하는 품목별 기준과 정상 참조 사진입니다.</p>
        </div>
        <button className="btn" onClick={() => go("home")}>
          <Grid2X2 />
          검사 목록
        </button>
      </div>
      <div className="dbline">
        <Database /> 외관 검사 기준 <span /> <Boxes /> {setup.categories.length}
        개 품목 <span /> <Check /> 정상 참조{" "}
        {setup.categories.reduce((n, c) => n + c.refs.length, 0)}장
      </div>
      <section className="knowledgeGrid">
        {setup.categories.map((c) => (
          <article className="panel rule" key={c.category}>
            <div className="row">
              <h3>{c.name}</h3>
              <code>{c.code}</code>
            </div>
            <p>{c.guide}</p>
            <div className="pair">
              {c.refs.map((r) => (
                <figure key={r}>
                  <img src={"/api/ref/" + r} alt={c.name + " 정상 " + r} />
                  <figcaption>{r}</figcaption>
                </figure>
              ))}
            </div>
          </article>
        ))}
      </section>
    </div>
  );
}
