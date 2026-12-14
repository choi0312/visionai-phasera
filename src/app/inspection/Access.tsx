import { useState } from "react";
import { ScanLine, LockKeyhole, ArrowRight, LoaderCircle } from "lucide-react";

export default function Access({ done }: { done: () => void }) {
  const [pending, setPending] = useState(false),
    [error, setError] = useState("");
  return (
    <div className="ps access">
      <form
        className="panel"
        onSubmit={async (e) => {
          e.preventDefault();
          const form = e.currentTarget;
          const password = String(
            new FormData(form).get("password") || "",
          ).trim();
          if (pending || !password) return;
          setPending(true);
          setError("");
          try {
            const r = await fetch("/api/login", {
              method: "POST",
              headers: {
                "X-Phasera": "inspection",
                "Content-Type": "application/json",
              },
              body: JSON.stringify({ password }),
            });
            if (!r.ok) {
              setError(
                r.status === 429
                  ? "잠시 후 다시 접속해 주세요."
                  : "접속 암호를 다시 확인하세요.",
              );
              return;
            }
            form.reset();
            done();
          } catch {
            setError("검사 서버와 연결할 수 없습니다.");
          } finally {
            setPending(false);
          }
        }}
      >
        <div className="brand">
          <span>
            <ScanLine size={24} />
          </span>
          Phasera
        </div>
        <h1>품질검사 시스템</h1>
        <p>검사 목록을 열려면 작업자 암호를 입력하세요.</p>
        <label className="search">
          <LockKeyhole />
          <input
            type="password"
            aria-label="접속 암호"
            name="password"
            maxLength={128}
            autoComplete="current-password"
            placeholder="접속 암호"
            required
          />
        </label>
        {error && <p role="alert">{error}</p>}
        <button className="btn primary" disabled={pending}>
          접속하기{" "}
          {pending ? <LoaderCircle className="spin" /> : <ArrowRight />}
        </button>
      </form>
    </div>
  );
}
