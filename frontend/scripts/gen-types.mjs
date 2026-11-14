// 결과 JSON 스키마(백엔드 Pydantic에서 생성)로 TypeScript 타입을 만든다.
// 스키마가 바뀌면 `bun run gen:types`로 다시 생성한다. 생성 파일은 손으로 고치지 않는다.
import { readFile, writeFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { compile } from "json-schema-to-typescript";

const schemaPath = fileURLToPath(
  new URL("../../agent-adoption/schema/analysis_result.schema.json", import.meta.url),
);
const outPath = fileURLToPath(new URL("../src/api/analysisResult.ts", import.meta.url));

const schema = JSON.parse(await readFile(schemaPath, "utf-8"));
const banner =
  "/* 자동 생성 파일: 직접 고치지 마세요. 원본은 agent-adoption/schema/analysis_result.schema.json, 생성은 `bun run gen:types`. */";
const code = await compile(schema, "AnalysisResult", {
  bannerComment: banner,
  additionalProperties: false,
  strictIndexSignatures: true,
  style: { semi: true, singleQuote: false, printWidth: 100 },
});
await writeFile(outPath, code, "utf-8");
console.log(`생성: ${outPath}`);
