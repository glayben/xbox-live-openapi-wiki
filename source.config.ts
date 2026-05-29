import { defineConfig, defineDocs } from "fumadocs-mdx/config";
import { metaSchema, pageSchema } from "fumadocs-core/source/schema";
import z from "zod";

export const docs = defineDocs({
  dir: "content/docs",
  docs: {
    schema: pageSchema.extend({
      short_description: z.string().max(160).optional(),
    }),
  },
  meta: {
    schema: metaSchema,
  },
});

export default defineConfig({});
