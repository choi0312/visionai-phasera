import { useState } from "react";
import {
  ArrowDownWideNarrow,
  ArrowUpNarrowWide,
  Check,
  CheckCheck,
  Plus,
  Search,
  X,
  ArrowUpRight,
  Clock3,
  ImagePlus,
} from "lucide-react";
import { Setup, RecordItem, labels, media } from "./api";

export const when = (date: string) =>
  new Date(date).toLocaleString("ko-KR", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
export function Board({
  setup,
  upload,
  open,
  repeat,
  latest,
  hide,
}: {
  setup: Setup;
  upload: () => void;
  open: (r: RecordItem) => void;
  repeat: (r: RecordItem) => void;
  latest: string;
  hide: () => void;
}) {
  const [query, setQuery] = useState(""),
    [filter, setFilter] = useState("all"),
    [reverse, setReverse] = useState(false);
  const records = setup.records;
  const list = records.map((r) => ({
    id: r.id,
    name: r.name,
    code: r.number,
    image: media(r.id, "thumb"),
    type: r.path === "vision" ? "Vision AI" : "MLLM",
    record: r,
  }));
  const groups = [
    "전체",
    "정상",
    "이상",
    "재검 요청",
    "물성시험 요청",
    "검토 완료",
  ];
  const match = (i: (typeof list)[number], s: string) =>
    s === "전체" || s === "all" || labels[i.record.verdict] === s;
  const visible = list.filter(
    (i) =>
      match(i, filter) &&
      [
        i.name,
        i.code,
        i.type,
        i.record?.filename,
        i.record?.category,
        i.record?.note,
        i.record?.checks.join(" "),
      ]
        .join(" ")
        .toLowerCase()
        .includes(query.trim().toLowerCase()),
  );
  if (reverse) visible.reverse();
  const last = records.find((i) => i.id === latest);
  return (
    <div className="canvas">
      <div className="headline">
        <div>
          <h1>
            검사 목록 <span>{list.length}</span>
          </h1>
          <p>
            이미지를 끌어 놓거나 새 검사를 선택하세요. 품목에 맞게 분석 모델을
            선택합니다.
          </p>
        </div>
        <div className="actions">
          <button className="btn primary" onClick={upload}>
            <Plus />새 검사
          </button>
        </div>
      </div>
      {last && (
        <div className="success" role="status">
          <CheckCheck />
          <div>
            <b>
              {last.number} · {last.name}
            </b>{" "}
            작업자 승인 완료 · 전체 목록에 추가했습니다.
          </div>
          <button className="repeat" onClick={() => repeat(last)}>
            같은 이미지로 새 검사
          </button>
          <button aria-label="알림 닫기" onClick={hide}>
            <X />
          </button>
        </div>
      )}
      {list.length > 0 ? (
        <>
          <div className="search">
            <Search />
            <input
              placeholder="검사 번호, 품목, 파일명, 검토 내용 검색"
              aria-label="검색"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
            {query && (
              <button onClick={() => setQuery("")} aria-label="검색 지우기">
                <X />
              </button>
            )}
          </div>
          <div className="filters">
            {groups.map((g, k) => (
              <button
                key={g}
                className={
                  filter === g || (k === 0 && filter === "all") ? "picked" : ""
                }
                onClick={() => setFilter(g)}
              >
                {g} <span>{list.filter((i) => match(i, g)).length}</span>
              </button>
            ))}
            <button className="sort" onClick={() => setReverse(!reverse)}>
              {reverse ? <ArrowUpNarrowWide /> : <ArrowDownWideNarrow />}
              {reverse ? "오래된 순" : "최신순"}
            </button>
          </div>
          <div className="cards">
            {visible.map(({ id, name, code, record: r, image, type }) => (
              <button
                key={id}
                className={
                  "tile " + r.verdict + (id === latest ? " entered" : "")
                }
                onClick={() => open(r)}
              >
                <div className="tileImage">
                  <img src={image} alt={name} />
                  {r?.phases && (
                    <img
                      className="coverMask"
                      alt=""
                      src={media(r.id, "mask")}
                    />
                  )}
                  <span className="tTag">{type}</span>
                  {id === latest && (
                    <span className="tNew">
                      <Check /> 방금 승인
                    </span>
                  )}
                </div>
                <div className="tileText">
                  <div className="row">
                    <h3>{name}</h3>
                    <code>{code}</code>
                  </div>
                  <strong className="verdict">
                    <i />
                    {r.imported && r.phases ? "분석 완료" : labels[r.verdict]}
                  </strong>
                  <p>
                    {r.checks.join(" · ") ||
                      (r.phases
                        ? "초정 Si " +
                          r.phases[1].percent.toFixed(2) +
                          "% · 공정 Si " +
                          r.phases[3].percent.toFixed(2) +
                          "%"
                        : r.imported && r.verdict !== r.suggestion
                          ? "기준 판정과 모델 제안 불일치"
                          : r.verdict !== r.suggestion
                            ? "작업자 의견 · " + r.note
                            : r.reason)}
                  </p>
                  <div className="foot">
                    <Clock3 />
                    {when(r.approved)}
                    <ArrowUpRight />
                  </div>
                </div>
              </button>
            ))}
          </div>
          {!visible.length && (
            <div className="empty">조건과 일치하는 검사가 없습니다.</div>
          )}
        </>
      ) : (
        <div className="starter">
          <button className="drop" onClick={upload}>
            <ImagePlus />
            <h2>첫 검사 사진을 놓아주세요</h2>
            <p>
              이미지를 자동으로 분류해 외관 검사 또는 4상 분할을 시작합니다.
            </p>
            <strong>파일 선택</strong>
          </button>
        </div>
      )}
    </div>
  );
}
