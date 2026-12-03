import {
  formatCharDelta,
  formatChars,
  formatDelta,
  formatElapsed,
  formatInterval,
  formatPText,
  markdownNote,
  receivedNote,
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

describe("receivedNote", () => {
  it("에이전트가 받는 글자가 화면보다 적으면 '화면 … 중 …'", () => {
    expect(receivedNote(12480, 3980)).toBe("화면 12,480자 중 3,980자");
  });

  it("숨은 메뉴처럼 화면에 없는 글이 들어가 더 많으면 '중'이라고 쓰지 않는다", () => {
    expect(receivedNote(10973, 12384)).toBe("화면 10,973자보다 많은 12,384자 (숨은 글 포함)");
  });
});

describe("markdownNote", () => {
  it("사본에서 늘어난 마크다운 길이를 원본과 함께 적는다", () => {
    expect(markdownNote(6928, 7083)).toBe("에이전트가 받는 마크다운(기호 포함)은 6,928자에서 7,083자가 됐습니다.");
  });

  it("길이가 같으면 '그대로', 길이 제한에 걸린 페이지는 뒤쪽이 밀려 잘린다고 알린다", () => {
    expect(markdownNote(5120, 5120)).toBe("에이전트가 받는 마크다운(기호 포함)은 5,120자 그대로입니다.");
    expect(markdownNote(30000, 30000, true)).toBe(
      "에이전트가 받는 마크다운(기호 포함)은 길이 제한인 30,000자 그대로입니다. 앞에 넣은 만큼 뒤쪽이 잘립니다.",
    );
  });
});

describe("formatElapsed", () => {
  it("초, 그리고 1분부터는 분과 초로 쓴다", () => {
    expect(formatElapsed(0)).toBe("0초");
    expect(formatElapsed(45_900)).toBe("45초");
    expect(formatElapsed(130_000)).toBe("2분 10초");
    expect(formatElapsed(-5)).toBe("0초");
  });
});
