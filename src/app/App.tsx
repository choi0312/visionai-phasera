import { useState, useEffect, useRef } from "react";
import { AlertCircle, UploadCloud } from "lucide-react";
import {
  Setup,
  Step,
  Inspection,
  RecordItem,
  Review,
  init,
  inspect,
  approve,
  media,
  originalFile,
} from "./inspection/api";
import { Shell, Knowledge, Page } from "./inspection/Brand";
import { Board } from "./inspection/Board";
import { ReviewPage } from "./inspection/Review";
import "./inspection/app.css";
import Access from "./inspection/Access";

const message = (e: unknown) =>
  e instanceof Error ? e.message : "요청을 완료할 수 없습니다.";
export default function App() {
  const [locked, setLocked] = useState(false);
  const [setup, setSetup] = useState<Setup | null>(null);
  const [page, setPage] = useState<Page>("home"),
    [from, setFrom] = useState<Page>("home");
  const [file, setFile] = useState<File>(),
    [preview, setPreview] = useState("");
  const [data, setData] = useState<Partial<Inspection>>({}),
    [record, setRecord] = useState<RecordItem>();
  const [steps, setSteps] = useState<Step[]>([]),
    [live, setLive] = useState(""),
    [cat, setCat] = useState("");
  const [busy, setBusy] = useState(false),
    [saving, setSaving] = useState(false),
    [done, setDone] = useState(false);
  const [err, setErr] = useState(""),
    [latest, setLatest] = useState(""),
    [drop, setDrop] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null),
    abort = useRef<AbortController | null>(null);
  const scrollTop = () => window.scrollTo(0, 0);
  const refresh = () =>
    init()
      .then((s) => {
        setSetup(s);
        setLocked(false);
        setErr("");
      })
      .catch(() =>
        setErr("검사 서버에 연결할 수 없습니다. 잠시 후 다시 연결하세요."),
      );
  useEffect(() => {
    const lock = () => {
      abort.current?.abort();
      setSetup(null);
      setPage("home");
      setFile(undefined);
      setRecord(undefined);
      setPreview("");
      setLocked(true);
    };
    window.addEventListener("phasera:expired", lock);
    void refresh();
    return () => {
      abort.current?.abort();
      window.removeEventListener("phasera:expired", lock);
    };
  }, []);
  useEffect(
    () => () => {
      if (preview.startsWith("blob:")) URL.revokeObjectURL(preview);
    },
    [preview],
  );
  useEffect(() => {
    if (!latest) return;
    const t = setTimeout(() => setLatest(""), 6500);
    return () => clearTimeout(t);
  }, [latest]);
  const go = (to: Page) => {
    if (saving) return;
    abort.current?.abort();
    setPage(to);
    setRecord(undefined);
    setFile(undefined);
    setPreview("");
    setErr("");
    setLatest("");
    setBusy(false);
    scrollTop();
  };
  const run = async (f: File, category = "") => {
    if (saving) return;
    if (
      !["image/png", "image/jpeg", "image/webp"].includes(f.type) ||
      f.size > 20 * 1024 ** 2
    ) {
      setErr("20MB 이하의 PNG, JPG, WebP 사진 한 장을 선택하세요.");
      return;
    }
    abort.current?.abort();
    const ctrl = new AbortController();
    abort.current = ctrl;
    if (page !== "inspect") setFrom(page);
    setPage("inspect");
    setFile(f);
    setLatest("");
    setPreview(URL.createObjectURL(f));
    setCat(category);
    setRecord(undefined);
    setData({});
    setSteps([]);
    setDone(false);
    setBusy(true);
    setErr("");
    setLive("");
    scrollTop();
    try {
      await inspect(f, category, ctrl.signal, (event) => {
        if (ctrl.signal.aborted) return;
        switch (event.kind) {
          case "stage":
            setSteps((prev) => [...prev, event.step]);
            if (event.data) setData(event.data);
            break;
          case "result":
            setData(event.data);
            setDone(true);
            break;
          case "token":
            setLive(event.text);
            break;
          case "error":
            setErr(event.error);
            break;
        }
      });
    } catch (e) {
      if (!ctrl.signal.aborted) setErr(message(e));
    } finally {
      if (!ctrl.signal.aborted) setBusy(false);
    }
  };
  const repeat = async (item: RecordItem) => {
    if (saving || busy) return;
    abort.current?.abort();
    const ctrl = new AbortController();
    abort.current = ctrl;
    setErr("");
    try {
      const original = await originalFile(item, ctrl.signal);
      if (!ctrl.signal.aborted) await run(original);
    } catch (e) {
      if (!ctrl.signal.aborted) setErr(message(e));
    }
  };
  const submit = async (rev: Review) => {
    if (!done || saving || !data.id) return;
    setSaving(true);
    setErr("");
    try {
      const item = await approve(data.id, rev);
      setSetup(
        (s) =>
          s && {
            ...s,
            records: [item, ...s.records.filter((r) => r.id !== item.id)],
          },
      );
      setPage("home");
      setLatest(item.id);
      setPreview("");
      setFile(undefined);
      scrollTop();
    } catch (e) {
      setErr(message(e));
    } finally {
      setSaving(false);
    }
  };
  function showRecord(r: RecordItem) {
    abort.current?.abort();
    setFrom("home");
    setRecord(r);
    setPage("inspect");
    setErr("");
    setData(r);
    setSteps(r.steps);
    setPreview(media(r.id));
    setDone(true);
    setBusy(false);
    scrollTop();
  }
  const upload = () => {
    if (!saving && fileInput.current) {
      fileInput.current.value = "";
      fileInput.current.click();
    }
  };
  if (locked) return <Access done={refresh} />;
  return (
    <div
      onDragOver={(e) => {
        e.preventDefault();
        if (setup && !saving) setDrop(true);
      }}
      onDragLeave={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget as Node)) setDrop(false);
      }}
      onDrop={(e) => {
        e.preventDefault();
        setDrop(false);
        if (!setup || saving) return;
        if (e.dataTransfer.files.length !== 1) {
          setErr("한 번에 사진 한 장씩 검사해 주세요.");
          return;
        }
        void run(e.dataTransfer.files[0]);
      }}
    >
      <input
        hidden
        ref={fileInput}
        type="file"
        accept="image/png,image/jpeg,image/webp"
        onChange={(e) => {
          const f = e.currentTarget.files?.[0];
          e.currentTarget.value = "";
          if (f) void run(f);
        }}
      />
      <Shell setup={setup} page={page} go={go} upload={upload}>
        {drop && (
          <div className="dropOverlay">
            <UploadCloud />
            검사할 이미지 한 장을 놓으세요
          </div>
        )}
        {page !== "inspect" && err && (
          <div className="alert" role="alert">
            <AlertCircle />
            {err}
            <button onClick={refresh}>다시 연결</button>
          </div>
        )}
        {!setup ? (
          !err && <div className="empty">검사 환경을 확인하고 있습니다.</div>
        ) : page === "inspect" ? (
          <ReviewPage
            key={preview}
            setup={setup}
            data={data}
            record={record}
            fileName={record?.filename || file?.name || ""}
            preview={preview}
            steps={steps}
            busy={busy}
            error={err}
            liveText={live}
            saving={saving}
            complete={done}
            initialCategory={cat}
            retry={(v) => file && run(file, v)}
            repeat={repeat}
            back={() => go(from)}
            submit={submit}
          />
        ) : page === "knowledge" ? (
          <Knowledge setup={setup} go={go} />
        ) : (
          <Board
            key={page}
            setup={setup}
            upload={upload}
            open={showRecord}
            repeat={repeat}
            latest={latest}
            hide={() => setLatest("")}
          />
        )}
      </Shell>
    </div>
  );
}
