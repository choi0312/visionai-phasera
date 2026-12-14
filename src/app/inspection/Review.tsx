import { Routing, RoutingTrace } from "./Routing";
import { useState, useEffect } from "react";
import {
  ArrowLeft,
  ArrowRight,
  Check,
  CheckCircle,
  Database,
  FileText,
  Images,
  LoaderCircle,
  Maximize,
  Minus,
  Plus,
  RotateCcw,
  ScanLine,
  TriangleAlert,
  X,
} from "lucide-react";
import {
  Inspection,
  RecordItem,
  Review,
  Step,
  Setup,
  Verdict,
  labels,
  media,
} from "./api";
import { when } from "./Board";

export type Props = {
  setup: Setup;
  data: Partial<Inspection>;
  record?: RecordItem;
  steps: Step[];
  preview: string;
  fileName: string;
  liveText: string;
  busy: boolean;
  complete: boolean;
  saving: boolean;
  error: string;
  initialCategory: string;
  back: () => void;
  retry: (cat: string) => void;
  repeat: (r: RecordItem) => void;
  submit: (r: Review) => void;
};
const refPath = (key: string) => "/api/ref/" + key;
function TimeElapsed({ offset }: { offset: number }) {
  const [duration, setDuration] = useState(offset / 1000);
  useEffect(() => {
    const origin = performance.now() - offset;
    const timer = setInterval(
      () => setDuration((performance.now() - origin) / 1000),
      100,
    );
    return () => clearInterval(timer);
  }, [offset]);
  return <span>진행 중 · {duration.toFixed(1)} s</span>;
}
function Progress({ steps, busy }: { steps: Step[]; busy: boolean }) {
  return (
    <div className="flow">
      {steps.map((s, i) => (
        <div
          className={
            "flowStep " + (busy && i === steps.length - 1 ? "now" : "")
          }
          key={s.key}
        >
          {busy && i === steps.length - 1 ? (
            <LoaderCircle className="spin" />
          ) : (
            <CheckCircle />
          )}
          <span>{s.label}</span>
          <time title="검사 시작 후 경과 시간">
            {s.ms < 1000 ? s.ms + " ms" : (s.ms / 1000).toFixed(1) + " s"}
          </time>
        </div>
      ))}
    </div>
  );
}
function Metallurgy({ data, checks }: { data: Inspection; checks: string[] }) {
  const ph = data.phases!;
  const delta =
    ((ph[3].pixels - ph[1].pixels) * 100) /
    ph.reduce((n, i) => n + i.pixels, 0);
  return (
    <>
      <div className="row">
        <h2>조직별 면적분율</h2>
        <code>512 × 368 px</code>
      </div>
      <div className="stack">
        {ph.map((p) => (
          <div
            key={p.label}
            style={{ width: p.percent + "%", backgroundColor: p.color }}
            title={p.label + " " + p.percent + "%"}
          />
        ))}
      </div>
      <div className="legend">
        {ph.map((p) => (
          <div key={p.label}>
            <div className="row">
              <i style={{ background: p.color }} />
              <b>{p.label}</b>
              <strong>{p.percent.toFixed(2)}%</strong>
            </div>
            <p>{p.guide}</p>
          </div>
        ))}
      </div>
      <div className="advice">
        <b>
          {delta === 0
            ? "두 Si의 면적분율이 같습니다."
            : (delta > 0 ? "공정 Si가 초정 Si" : "초정 Si가 공정 Si") +
              "보다 " +
              Math.abs(delta).toFixed(2) +
              "%p 높습니다."}
        </b>
        <p>
          이 시야의 면적비만으로 강성이나 합격 여부를 결정할 수 없습니다. 조대한
          초정 Si와 Al₃Ni는 주조성·연신율 검토의 단서입니다.
        </p>
        <a
          href="https://doi.org/10.1016/j.jallcom.2024.176580"
          target="_blank"
          rel="noreferrer"
        >
          Lee 외 · Al-18Si-8Ni 연구 ↗
        </a>
      </div>
      {checks.length > 0 && (
        <div className="savedChecks">
          {checks.map((s) => (
            <div key={s}>
              <Check />
              {s}
            </div>
          ))}
        </div>
      )}
    </>
  );
}

export function ReviewPage({
  setup,
  data: d,
  record: r,
  steps,
  preview,
  fileName,
  busy,
  saving,
  error,
  liveText,
  complete,
  initialCategory,
  back,
  retry,
  repeat,
  submit,
}: Props) {
  const [confirmed, setConfirmed] = useState(false);
  const [alpha, setAlpha] = useState(65),
    [zoom, setZoom] = useState(1),
    [lightbox, setLightbox] = useState(""),
    [edited, setEdited] = useState<Verdict>(),
    [checks, setChecks] = useState<string[]>([]),
    [note, setNote] = useState(""),
    [cat, setCat] = useState(initialCategory);
  const metal = d.path === "vision";
  const chosen = edited || d.suggestion;
  const override = !!edited && chosen !== d.suggestion;
  const valid =
    complete &&
    !busy &&
    !saving &&
    cat === initialCategory &&
    (metal
      ? checks.length > 0
      : confirmed && !!chosen && (!override || note.trim().length > 0));
  const decision = checks.includes(setup.checks[0])
    ? "검토 완료"
    : checks.includes(setup.checks[4])
      ? "물성시험 요청"
      : "재검 요청";
  const toggle = (key: string) => {
    setChecks((prev) =>
      prev.includes(key)
        ? prev.filter((x) => x !== key)
        : key === setup.checks[0]
          ? [key]
          : [...prev.filter((x) => x !== setup.checks[0]), key],
    );
  };
  const mask = metal && d.phases && d.id ? media(d.id, "mask") : "";
  const deciding = busy && !error && !steps.some((s) => s.key === "model");
  return (
    <div className="canvas reviewPage">
      <div className="detailTitle">
        <button className="mini" onClick={back} aria-label="목록으로">
          <ArrowLeft />
        </button>
        <div>
          <h1>
            {d.name || "새 검사"} {r && <code>{r.number}</code>}
          </h1>
          <p>
            {fileName} {d.width && " · " + d.width + " × " + d.height}
          </p>
        </div>
        {d.path && (
          <span className="kind">
            {metal ? "Vision AI · Segmentation" : "MLLM · RAG"}
          </span>
        )}
        <div className="grow" />
        {!r ? (
          <div className="pickCat">
            <select
              aria-label="품목 지정"
              value={cat}
              onChange={(e) => setCat(e.target.value)}
            >
              <option value="">품목 자동 식별</option>
              <option value="alloy">알루미늄 합금</option>
              {setup.categories.map((c) => (
                <option key={c.category} value={c.category}>
                  {c.name}
                </option>
              ))}
            </select>
            <button
              className="btn"
              disabled={saving || (busy && cat === initialCategory)}
              onClick={() => retry(cat)}
            >
              <RotateCcw />
              재검사
            </button>
          </div>
        ) : (
          <span className="stamp">
            <CheckCircle />
            {r.imported ? "기존 검사" : "승인됨"} · {when(r.approved)}
          </span>
        )}
      </div>
      {deciding ? (
        <Routing data={d} src={preview} model={setup.model} />
      ) : (
        <div className="columns">
          <div className="imageColumn">
            <div className="viewer panel">
              <div className="imageBar">
                {mask ? (
                  <div className="modes">
                    {[
                      [0, "원본"],
                      [65, "겹쳐 보기"],
                      [100, "분할"],
                    ].map(([a, l]) => (
                      <button
                        key={a}
                        className={
                          alpha === a || (a === 65 && alpha > 0 && alpha < 100)
                            ? "on"
                            : ""
                        }
                        onClick={() => setAlpha(Number(a))}
                      >
                        {l}
                      </button>
                    ))}
                  </div>
                ) : (
                  <b>검사 이미지</b>
                )}
                <div className="grow" />
                <button
                  className="icon"
                  aria-label="축소"
                  onClick={() => setZoom((x) => Math.max(1, x - 0.5))}
                >
                  <Minus />
                </button>
                <button
                  className="zoom"
                  title="원래 크기"
                  onClick={() => setZoom(1)}
                >
                  {zoom * 100}%
                </button>
                <button
                  className="icon"
                  aria-label="확대"
                  onClick={() => setZoom((x) => Math.min(3, x + 0.5))}
                >
                  <Plus />
                </button>
                <button
                  className="icon"
                  aria-label="큰 화면으로 보기"
                  onClick={() => setLightbox(preview)}
                >
                  <Maximize />
                </button>
              </div>
              <div className="picture">
                <div
                  style={{ width: zoom * 100 + "%", height: zoom * 100 + "%" }}
                >
                  <div
                    className="bound"
                    style={{
                      width:
                        d.width && d.height
                          ? "min(100cqw, " + (100 * d.width) / d.height + "cqh)"
                          : "100%",
                      aspectRatio:
                        d.width && d.height
                          ? d.width + " / " + d.height
                          : undefined,
                    }}
                  >
                    <img src={preview} alt="검사 대상" />
                    {mask && (
                      <img
                        src={mask}
                        alt="조직 분할 마스크"
                        style={{
                          opacity: alpha / 100,
                          aspectRatio: d.width + " / " + d.height,
                        }}
                        className="overlay"
                      />
                    )}
                  </div>
                </div>
              </div>
              {mask && (
                <label className="opacity">
                  마스크 불투명도
                  <input
                    type="range"
                    min={0}
                    max={100}
                    value={alpha}
                    onChange={(e) => setAlpha(+e.currentTarget.value)}
                  />
                  <span>{alpha}%</span>
                </label>
              )}
            </div>
            <div className="panel pipeline">
              <div className="row">
                <h3>
                  <ScanLine />
                  {r ? "검사 기록" : "실시간 검사 과정"}
                </h3>
                <span
                  className="soft"
                  title="화면 표시 대기를 포함한 총 경과 시간"
                >
                  {busy ? (
                    <TimeElapsed
                      offset={steps.find((s) => s.key === "model")?.ms ?? 0}
                    />
                  ) : d.elapsed !== undefined ? (
                    d.elapsed.toFixed(2) + " s"
                  ) : (
                    ""
                  )}
                </span>
              </div>
              <RoutingTrace data={d} />
              <Progress steps={steps} busy={busy} />
              {d.model && (
                <div className="modelInfo">
                  {d.model} <span>·</span>{" "}
                  {d.manual
                    ? "품목 직접 지정"
                    : metal
                      ? "등록된 미세조직과 유사"
                      : "전용 분할 모델 미등록"}
                </div>
              )}
            </div>
          </div>
          <section className="panel detailPanel">
            {r && (
              <div className={"savedVerdict " + r.verdict}>
                <strong className="verdict">
                  <CheckCircle />
                  {r.imported
                    ? metal
                      ? "기존 분석 · 분할 완료"
                      : "데이터 기준 판정 · " + labels[r.verdict]
                    : "작업자 판정 · " + labels[r.verdict]}
                </strong>
                {r.note && <p>{r.note}</p>}
              </div>
            )}
            {!d.path && busy && (
              <div className="pending">
                <LoaderCircle className="spin" />
                품목 식별 중
              </div>
            )}
            {metal ? (
              d.phases ? (
                <Metallurgy data={d as Inspection} checks={r?.checks || []} />
              ) : (
                busy && (
                  <div className="pending">
                    <LoaderCircle className="spin" />네 가지 조직을 분할하는 중
                  </div>
                )
              )
            ) : (
              d.path && (
                <>
                  <div className="row">
                    <h2>
                      <Database />
                      검사 기준 검색
                    </h2>
                    <code>{d.code}</code>
                  </div>
                  {d.guide && (
                    <div className="guide in">
                      <small>DOMAIN KNOWLEDGE</small>
                      <p>{d.guide}</p>
                    </div>
                  )}
                  {d.refs && (
                    <div className="refs in">
                      <div className="row">
                        <b>
                          <Images />
                          정상 참조 이미지
                        </b>
                        <small>VISUAL FEW-SHOT</small>
                      </div>
                      <div className="pair">
                        {d.refs.map((key) => (
                          <button
                            key={key}
                            onClick={() => setLightbox(refPath(key))}
                          >
                            <img src={refPath(key)} alt={"정상 참조 " + key} />
                            <span>정상 · {key}</span>
                          </button>
                        ))}
                      </div>
                    </div>
                  )}
                  {(d.reason || busy) && (
                    <div className="aiResult">
                      <div className="row">
                        <h2>AI 판정 근거</h2>
                        {d.suggestion ? (
                          <b className={"verdict " + d.suggestion}>
                            <i />
                            {d.suggestion === "review"
                              ? "판단 보류"
                              : labels[d.suggestion]}
                          </b>
                        ) : (
                          <LoaderCircle className="spin" />
                        )}
                      </div>
                      <p aria-live="polite">
                        {d.reason ||
                          liveText ||
                          (steps.at(-1)?.key === "infer"
                            ? "비교 결과를 기다리고 있습니다. GPU가 대기 상태였다면 모델 준비에 수 분이 걸릴 수 있습니다."
                            : steps.at(-1)?.label + " 중…")}
                      </p>
                    </div>
                  )}
                </>
              )
            )}
            {error && (
              <div className="alert" role="alert">
                <TriangleAlert />
                {error}
              </div>
            )}
            {complete && !r && (
              <div className="operatorReview in">
                <div className="row">
                  <h2>작업자 검토</h2>
                  <span className="waiting">
                    {cat !== initialCategory
                      ? "품목 변경 · 재검사 필요"
                      : "승인 대기"}
                  </span>
                </div>
                {metal ? (
                  <>
                    {setup.checks.map((c) => (
                      <label key={c} className="checkItem">
                        <input
                          type="checkbox"
                          checked={checks.includes(c)}
                          onChange={() => toggle(c)}
                        />
                        {c}
                      </label>
                    ))}
                    {checks.length > 0 && (
                      <div className="resolution">
                        목록에 기록할 조치 <b>{decision}</b>
                      </div>
                    )}
                  </>
                ) : (
                  <div className="decisions">
                    {(["normal", "anomaly", "review"] as const).map((v) => (
                      <button
                        key={v}
                        aria-pressed={chosen === v}
                        className={chosen === v ? "selected " + v : v}
                        onClick={() => {
                          setEdited(v);
                          setConfirmed(false);
                        }}
                      >
                        {chosen === v && <Check />}
                        {labels[v]}
                      </button>
                    ))}
                  </div>
                )}
                {!metal && (
                  <label className="checkItem decisionCheck">
                    <input
                      type="checkbox"
                      checked={confirmed}
                      onChange={(e) => setConfirmed(e.target.checked)}
                    />
                    원본과 판정 근거를 검토했습니다.
                  </label>
                )}
                <textarea
                  value={note}
                  maxLength={500}
                  onChange={(e) => setNote(e.target.value)}
                  placeholder={
                    override
                      ? "AI 판정을 변경한 이유를 입력하세요 (필수)"
                      : "작업자 메모 (선택)"
                  }
                  aria-label="작업자 메모"
                  rows={1}
                />
                <button
                  className="btn primary submitBtn"
                  disabled={!valid}
                  onClick={() =>
                    submit({
                      verdict: metal ? undefined : chosen,
                      confirmed: metal ? checks.length > 0 : confirmed,
                      checks,
                      note,
                    })
                  }
                >
                  {saving ? <LoaderCircle className="spin" /> : <CheckCircle />}
                  {metal && !checks.length
                    ? "검토 기준을 선택하세요"
                    : "승인 후 목록에 추가"}
                  <ArrowRight />
                </button>
              </div>
            )}
            {r && (
              <>
                <button
                  className="btn primary submitBtn repeat"
                  onClick={() => repeat(r)}
                >
                  <RotateCcw />
                  같은 이미지로 새 검사
                </button>
                <button onClick={back} className="btn submitBtn">
                  <FileText />
                  전체 목록으로 돌아가기
                </button>
              </>
            )}
          </section>
        </div>
      )}
      {lightbox && (
        <div
          role="dialog"
          aria-label="이미지 확대"
          className="lightbox"
          onClick={() => setLightbox("")}
          onKeyDown={(e) => {
            if (e.key === "Escape") setLightbox("");
          }}
        >
          <button aria-label="닫기" autoFocus>
            <X />
          </button>
          <div>
            <img src={lightbox} alt="확대 이미지" />
            {lightbox === preview && mask && (
              <img
                src={mask}
                style={{ opacity: alpha / 100 }}
                className="overlay"
                alt="분할 마스크"
              />
            )}
          </div>
        </div>
      )}
    </div>
  );
}
