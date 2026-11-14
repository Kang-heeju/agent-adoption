// 예시 결과가 백엔드 결과 JSON 스키마(프론트와의 계약)를 만족하는지 확인한다.
import Ajv2020 from "ajv/dist/2020";
import addFormats from "ajv-formats";
import schema from "../../../agent-adoption/schema/analysis_result.schema.json";
import { minimalResult } from "../test/factories";
import demo from "./demoResult.json";

function validator() {
  const ajv = new Ajv2020({ allErrors: true, strict: false });
  addFormats(ajv);
  return ajv.compile(schema);
}

describe("결과 JSON 스키마", () => {
  it("예시 결과(demoResult.json)가 스키마를 만족한다", () => {
    const validate = validator();
    expect(validate(demo), JSON.stringify(validate.errors, null, 2)).toBe(true);
  });

  it("테스트용 최소 결과도 스키마를 만족한다", () => {
    const validate = validator();
    expect(validate(minimalResult()), JSON.stringify(validate.errors, null, 2)).toBe(true);
  });

  it("예시는 가짜 상품(example 도메인)이다", () => {
    expect(new URL(demo.url).hostname.endsWith("example.com")).toBe(true);
  });
});
