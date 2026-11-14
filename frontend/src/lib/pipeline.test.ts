import { dropDelta, DROPS, funnelStages, reachOf, STAGES } from "./pipeline";

const METRICS = { rendered_text_chars: 12480, raw_text_chars: 5310, converted_chars: 4620, webfetch_chars: 3980 };

describe("pipeline", () => {
  it("네 단계의 글자 수와 화면 대비 비율을 만든다", () => {
    const stages = funnelStages(METRICS);
    expect(stages.map((stage) => stage.chars)).toEqual([12480, 5310, 4620, 3980]);
    expect(stages[0]).toMatchObject({ id: "screen", width: 1, share: 1 });
    expect(stages[3]?.share).toBeCloseTo(0.319, 3);
    expect(dropDelta(stages, "screen")).toBe(-7170);
    expect(dropDelta(stages, "agent")).toBeNull();
  });

  it("화면 글자 수가 없으면 비율 없이 가장 긴 단계에 맞춘다", () => {
    const stages = funnelStages({ ...METRICS, rendered_text_chars: null });
    expect(stages[0]).toMatchObject({ chars: null, width: 0, share: null });
    expect(stages[1]).toMatchObject({ width: 1, share: null });
    expect(dropDelta(stages, "screen")).toBeNull();
    expect(funnelStages(null)).toEqual([]);
  });

  it("정답 위치를 단계 순서로 바꾸고, 모든 손실 원인이 단계 사이에 놓인다", () => {
    const location = {
      fact_key: "x",
      in_webfetch: false,
      in_full_conversion: true,
      in_raw_text: true,
      in_raw_source: true,
      in_rendered_text: true,
      cause: "truncated" as const,
    };
    expect(reachOf(location)).toEqual([true, true, true, false]);
    expect(DROPS.map((drop) => drop.after)).toEqual(STAGES.slice(0, 3).map((stage) => stage.id));
    expect(DROPS.flatMap((drop) => drop.causes).sort()).toEqual(
      ["blocked", "image_only", "js_dependent", "lost_in_conversion", "truncated"].sort(),
    );
  });
});
