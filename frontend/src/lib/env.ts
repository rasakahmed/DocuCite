import { z } from "zod";

const apiUrlSchema = z
  .string()
  .min(1)
  .refine(
    (val) => val.startsWith("/") || z.string().url().safeParse(val).success,
    "Invalid API base URL"
  );

const publicEnvSchema = z.object({
  appName: z.string().min(1).default("DocuCite"),
  apiBaseUrl: apiUrlSchema.default("/api/v1"),
});

export type PublicEnv = z.infer<typeof publicEnvSchema>;

export function parsePublicEnv(raw: {
  NEXT_PUBLIC_APP_NAME?: string;
  NEXT_PUBLIC_API_BASE_URL?: string;
}): PublicEnv {
  return publicEnvSchema.parse({
    appName: raw.NEXT_PUBLIC_APP_NAME || undefined,
    apiBaseUrl: raw.NEXT_PUBLIC_API_BASE_URL || undefined,
  });
}

// In browser, always prefer same-origin /api/v1 proxy so HttpOnly auth cookies work seamlessly
export const env: PublicEnv = {
  appName: process.env.NEXT_PUBLIC_APP_NAME || "DocuCite",
  apiBaseUrl: "/api/v1",
};
