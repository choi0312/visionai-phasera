import {
  ScanLine,
  Layers,
  Network,
  ArrowRight,
  CheckCircle,
  LoaderCircle,
} from "lucide-react";
import type { Inspection } from "./api";

export function Routing({
  data: d,
  src,
  model,
}: {
  data: Partial<Inspection>;
  src: string;
  model: string;
}) {
  const vision = d.path === "vision";
  const reading = !d.path;
  return (
    <section className="routeBox panel" aria-live="polite">
      <div className="routeArt">
        <img src={src} alt="검사 대상 원본" />
        <div className="scanBeam" />
        <span>
          <ScanLine /> 이미지 특징 분석
        </span>
      </div>
      <div className="routeBody">
        <div className="routeHeader">
          <div>
            <small>MODEL SELECTION</small>
            <h1>{reading ? "이미지 분석 중" : d.name + " · 검사 경로 선택"}</h1>
          </div>
          <LoaderCircle className="spin" />
        </div>
        <div className="routeNodes">
          <b>
            <CheckCircle />
            이미지 수신
          </b>
          <ArrowRight />
          <b className={reading ? "" : "done"}>
            <ScanLine />
            특징 대조
          </b>
          <ArrowRight />
          <b className="pick">
            <Network />
            모델 선택
          </b>
        </div>
        <p className="routeBasis">
          {reading
            ? "색상, 밝기, 질감을 분석합니다."
            : d.manual
              ? "작업자가 선택한 품목의 검사 기준을 사용합니다."
              : vision
                ? "미세조직의 밝기와 질감이 등록 범위에 들어와 전용 분할 모델을 선택했습니다."
                : "전용 분할 모델의 적용 대상이 아닙니다. 식별된 품목의 검사 기준과 정상 사진으로 비교합니다."}
        </p>
        <div className="branchList">
          {([true, false] as const).map((isVision) => {
            const selected = !reading && isVision === vision;
            return (
              <div
                key={String(isVision)}
                className={"branch " + (selected ? "chosen" : "")}
              >
                <span>{isVision ? <Layers /> : <Network />}</span>
                <div>
                  <b>{isVision ? "Vision AI · U-Net" : "MLLM · Qwen3-VL"}</b>
                  <p>
                    {isVision
                      ? "알루미늄 합금 4상 분할"
                      : "외관 검사 · 기준 검색 및 비교"}
                  </p>
                </div>
                {selected && (
                  <strong>
                    <CheckCircle />
                    선택
                  </strong>
                )}
              </div>
            );
          })}
        </div>
        <div className="routeNext">
          {reading
            ? "입력 이미지 확인 중"
            : (vision ? "U-Net" : model) + " 추론으로 이동합니다."}
        </div>
      </div>
    </section>
  );
}

export function RoutingTrace({ data: d }: { data: Partial<Inspection> }) {
  const e = d.routing;
  if (!d.path || !e) return null;
  return (
    <details className="routingTrace">
      <summary>
        <span>
          {d.manual ? "품목 지정" : "자동 선택"}
          <ArrowRight />
          {d.path === "vision" ? "Vision AI · U-Net" : "MLLM · Qwen3-VL"}
        </span>
        <span>선택 근거</span>
      </summary>
      <p>
        {d.manual
          ? "작업자가 선택한 품목을 적용했습니다."
          : d.path === "vision"
            ? "알루미늄 조직의 밝기·색상·질감 분포와 일치합니다."
            : "전용 모델의 적용 범위에 해당하지 않아 품목별 외관 기준을 적용했습니다."}
      </p>
      <dl>
        <div>
          <dt>합금 기준과의 거리</dt>
          <dd>{e.alloyDistance.toFixed(3)}</dd>
        </div>
        <div>
          <dt>외관 기준과의 거리</dt>
          <dd>{e.productDistance.toFixed(3)}</dd>
        </div>
      </dl>
      <p>
        거리가 작을수록 시각 특징이 비슷합니다. 자동 선택 시 합금 거리가{" "}
        {e.limit.toFixed(3)} 이하이고 외관 거리의 85% 미만이면 U-Net을
        사용합니다.
      </p>
    </details>
  );
}
