// 서버가 접근 코드를 요구할 때(AGENT_ADOPTION_API_TOKEN) 이 브라우저에 저장해 두고 요청마다 보낸다.
const STORAGE_KEY = "agent-adoption.access-code";

// 저장소를 못 쓰는 브라우저(사생활 보호 모드 등)에서는 이 탭이 열려 있는 동안만 기억한다.
let remembered: string | null = null;

export function readAccessCode(): string | null {
  try {
    return window.localStorage.getItem(STORAGE_KEY)?.trim() || remembered;
  } catch {
    return remembered;
  }
}

export function saveAccessCode(code: string): void {
  remembered = code.trim() || null;
  try {
    window.localStorage.setItem(STORAGE_KEY, code.trim());
  } catch {
    // 저장하지 못해도 이 탭에서는 위의 값으로 요청을 보낸다. 새로 열면 다시 묻는다.
  }
}

/** 이 탭이 기억한 코드를 지운다 (테스트용: 저장소의 값은 그대로 둔다). */
export function forgetAccessCode(): void {
  remembered = null;
}

/** 문제가 있으면 안내 문구, 없으면 null. HTTP 헤더로 보내므로 서버와 같이 공백 없는 ASCII만 받는다. */
export function checkAccessCode(value: string): string | null {
  const code = value.trim();
  if (!code) return "접근 코드를 입력하세요.";
  if (!/^[\x21-\x7e]+$/.test(code)) {
    return "접근 코드는 공백 없이 영문·숫자·기호로만 되어 있습니다.";
  }
  return null;
}
