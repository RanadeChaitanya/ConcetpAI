// Contract test (Section 20.3): each hand-written Zod schema matches its JSON Schema snapshot
// in packages/contracts/schemas on property names, required properties and enum values.
import { expect, test } from "vitest";
import { z } from "zod";
import apiErrorJson from "../../../../packages/contracts/schemas/ApiError.json";
import apiErrorBodyJson from "../../../../packages/contracts/schemas/ApiErrorBody.json";
import architectQuestionJson from "../../../../packages/contracts/schemas/ArchitectQuestion.json";
import conceptPackageJson from "../../../../packages/contracts/schemas/ConceptPackage.json";
import conceptSummaryJson from "../../../../packages/contracts/schemas/ConceptSummary.json";
import packageSegmentJson from "../../../../packages/contracts/schemas/PackageSegment.json";
import simPackageRefJson from "../../../../packages/contracts/schemas/SimPackageRef.json";
import visualResultJson from "../../../../packages/contracts/schemas/VisualResult.json";
import questionOptionJson from "../../../../packages/contracts/schemas/QuestionOption.json";
import runCreatedJson from "../../../../packages/contracts/schemas/RunCreated.json";
import runEventJson from "../../../../packages/contracts/schemas/RunEvent.json";
import runStatusJson from "../../../../packages/contracts/schemas/RunStatus.json";
import {
  apiErrorBodySchema,
  apiErrorSchema,
  architectQuestionSchema,
  conceptPackageSchema,
  conceptSummarySchema,
  packageSegmentSchema,
  questionOptionSchema,
  runCreatedSchema,
  runEventSchema,
  runStatusSchema,
  simPackageRefSchema,
  visualResultSchema,
} from "./schemas";

type Json = { [key: string]: unknown };

/** Enum and const values under a node, stopping at nested objects (compared on their own). */
function values(node: unknown, top = true): unknown[] {
  if (Array.isArray(node)) return node.flatMap((item) => values(item, top));
  if (typeof node !== "object" || node === null) return [];
  const json = node as Json;
  if (!top && (json.properties || json.$ref)) return [];
  const own = [...((json.enum as unknown[]) ?? []), ...("const" in json ? [json.const] : [])];
  const nested = Object.entries(json)
    .filter(([key]) => key !== "enum" && key !== "const")
    .flatMap(([, value]) => values(value, false));
  return [...own, ...nested];
}

function shape(schema: Json) {
  const properties = schema.properties as Record<string, unknown>;
  return {
    keys: Object.keys(properties).sort(),
    required: [...((schema.required as string[]) ?? [])].sort(),
    closed: schema.additionalProperties === false,
    enums: Object.fromEntries(
      Object.entries(properties).map(([key, value]) => [key, values(value, false).sort()]),
    ),
  };
}

const pairs: [string, z.ZodType, Json][] = [
  ["ApiError", apiErrorSchema, apiErrorJson],
  ["ApiErrorBody", apiErrorBodySchema, apiErrorBodyJson],
  ["RunCreated", runCreatedSchema, runCreatedJson],
  ["RunStatus", runStatusSchema, runStatusJson],
  ["RunEvent", runEventSchema, runEventJson],
  ["ArchitectQuestion", architectQuestionSchema, architectQuestionJson],
  ["QuestionOption", questionOptionSchema, questionOptionJson],
  ["ConceptSummary", conceptSummarySchema, conceptSummaryJson],
  ["ConceptPackage", conceptPackageSchema, conceptPackageJson],
  ["PackageSegment", packageSegmentSchema, packageSegmentJson],
  ["VisualResult", visualResultSchema, visualResultJson],
  ["SimPackageRef", simPackageRefSchema, simPackageRefJson],
];

test.each(pairs)("%s matches its JSON Schema snapshot", (_, schema, snapshot) => {
  const generated = z.toJSONSchema(schema, { io: "output", unrepresentable: "any" }) as Json;
  expect(shape(generated)).toEqual(shape(snapshot));
});

test("the comparison notices a missing enum value and an extra property", () => {
  const status = shape(runStatusJson);
  expect(status.enums.status).toContain("awaiting_answers");
  expect(status.enums.available_depths).toEqual([1, 2, 3]);
  const narrowed = runStatusSchema.extend({ status: z.enum(["queued"]) });
  expect(shape(z.toJSONSchema(narrowed, { io: "output" }) as Json)).not.toEqual(status);
  const widened = runStatusSchema.extend({ extra: z.string() });
  expect(shape(z.toJSONSchema(widened, { io: "output" }) as Json)).not.toEqual(status);
});
