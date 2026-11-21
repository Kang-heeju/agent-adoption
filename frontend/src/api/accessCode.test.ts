import { checkAccessCode, forgetAccessCode, readAccessCode, saveAccessCode } from "./accessCode";

describe("access code", () => {
  afterEach(() => {
    window.localStorage.clear();
    forgetAccessCode();
  });

  it("저장한 코드를 다시 읽는다 (앞뒤 공백 제거)", () => {
    expect(readAccessCode()).toBeNull();
    saveAccessCode("  open-sesame ");
    expect(readAccessCode()).toBe("open-sesame");
  });

  it("저장소를 쓸 수 없어도 오류 없이 코드 없음으로 본다", () => {
    const blocked = vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new DOMException("denied");
    });
    expect(readAccessCode()).toBeNull();
    blocked.mockRestore();
  });

  it("저장소가 막힌 브라우저에서도 넣은 코드를 이 탭에서 계속 쓴다", () => {
    const denied = () => {
      throw new DOMException("denied");
    };
    const get = vi.spyOn(Storage.prototype, "getItem").mockImplementation(denied);
    const set = vi.spyOn(Storage.prototype, "setItem").mockImplementation(denied);
    saveAccessCode(" open-sesame ");
    expect(readAccessCode()).toBe("open-sesame");
    get.mockRestore();
    set.mockRestore();
  });

  it("서버가 받는 코드와 같은 규칙으로 검사한다 (공백 없는 ASCII)", () => {
    expect(checkAccessCode("open sesame")).toContain("공백");
  });

  it("헤더에 실을 수 없는 글자는 받지 않는다", () => {
    expect(checkAccessCode("open-sesame_42!")).toBeNull();
    expect(checkAccessCode("   ")).toContain("입력");
    expect(checkAccessCode("열려라 참깨")).toContain("영문");
  });
});
