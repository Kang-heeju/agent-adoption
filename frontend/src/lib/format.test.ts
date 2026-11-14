import {
  formatCharDelta,
  formatChars,
  formatDelta,
  formatInterval,
  formatPText,
  formatPValue,
  formatPercent,
  NOT_MEASURED,
  ratio,
  toCssPercent,
} from "./format";

describe("format", () => {
  it("비율을 퍼센트로, 없으면 '측정 안 됨'", () => {
    expect(formatPercent(0.375)).toBe("38%");
    expect(formatPercent(0)).toBe("0%");
    expect(formatPercent(null)).toBe(NOT_MEASURED);
    expect(formatPercent(undefined)).toBe(NOT_MEASURED);
  });

  it("글자 수와 비율", () => {
    expect(formatChars(12480)).toBe("12,480자");
    expect(formatChars(null)).toBe(NOT_MEASURED);
    expect(ratio(1, 4)).toBe(0.25);
    expect(ratio(1, 0)).toBeNull();
    expect(ratio(null, 4)).toBeNull();
  });

  it("전후 차이와 p값", () => {
    expect(formatDelta(0.375, 0.9375)).toBe("+56%p");
    expect(formatDelta(0.5, 0.25)).toBe("-25%p");
    expect(formatDelta(null, 0.5)).toBeNull();
    expect(formatPValue(0.0039)).toBe("0.004");
    expect(formatPValue(0.0004)).toBe("< 0.001");
    expect(formatPValue(null)).toBe(NOT_MEASURED);
    expect(formatPText(0.0039)).toBe("p = 0.004");
    expect(formatPText(0.0004)).toBe("p < 0.001");
    expect(formatPText(null)).toBe("p 측정 안 됨");
  });

  it("글자 수 변화, 신뢰구간, CSS 퍼센트", () => {
    expect(formatCharDelta(-7170)).toBe("−7,170자");
    expect(formatCharDelta(232)).toBe("+232자");
    expect(formatCharDelta(0)).toBe("변화 없음");
    expect(formatCharDelta(null)).toBeNull();
    expect(formatInterval(0.0301, 0.5635)).toBe("3%–56%");
    expect(formatInterval(null, 0.5)).toBeNull();
    expect(toCssPercent(0.25)).toBe("25%");
    expect(toCssPercent(1.4)).toBe("100%");
    expect(toCssPercent(-1)).toBe("0%");
  });
});
