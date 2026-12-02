import { z } from "zod";

const publicEnvSchema = z.object({
  appName: z.string().min(1).default("DocuCite"),
  apiBaseUrl: z.string().url().default("http://localhost:8000/api/v1"),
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

export const env = parsePublicEnv({
  NEXT_PUBLIC_APP_NAME: process.env.NEXT_PUBLIC_APP_NAME,
  NEXT_PUBLIC_API_BASE_URL: process.env.NEXT_PUBLIC_API_BASE_URL,
});
