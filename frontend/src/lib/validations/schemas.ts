import { z } from "zod";

export const loginSchema = z.object({
  email: z.string().trim().email("Enter a valid email address."),
  password: z.string().min(1, "Password is required."),
});

export type LoginFormValues = z.infer<typeof loginSchema>;

export const registerSchema = z
  .object({
    full_name: z
      .string()
      .trim()
      .min(2, "Full name must be at least 2 characters.")
      .max(150, "Full name must be 150 characters or fewer."),
    email: z.string().trim().email("Enter a valid email address."),
    password: z
      .string()
      .min(8, "Password must be at least 8 characters.")
      .max(128, "Password must be 128 characters or fewer."),
    confirmPassword: z.string().min(1, "Please confirm your password."),
  })
  .refine((vals) => vals.password === vals.confirmPassword, {
    path: ["confirmPassword"],
    message: "Passwords do not match.",
  });

export type RegisterFormValues = z.infer<typeof registerSchema>;

export const collectionFormSchema = z.object({
  name: z
    .string()
    .trim()
    .min(1, "Collection name is required.")
    .max(150, "Collection name must be 150 characters or fewer."),
  description: z
    .string()
    .trim()
    .max(1000, "Description must be 1000 characters or fewer.")
    .optional()
    .or(z.literal("")),
});

export type CollectionFormValues = z.infer<typeof collectionFormSchema>;

export const renameConversationSchema = z.object({
  title: z
    .string()
    .trim()
    .min(1, "Conversation title is required.")
    .max(255, "Title must be 255 characters or fewer."),
});

export type RenameConversationValues = z.infer<typeof renameConversationSchema>;

export const questionComposerSchema = z.object({
  question: z
    .string()
    .trim()
    .min(1, "Enter a question about your documents.")
    .max(4000, "Question must be 4000 characters or fewer."),
});

export type QuestionComposerValues = z.infer<typeof questionComposerSchema>;

export const MAX_UPLOAD_SIZE_MB = 25;
export const MAX_UPLOAD_BYTES = MAX_UPLOAD_SIZE_MB * 1024 * 1024;
export const ALLOWED_EXTENSIONS = [".pdf", ".txt"];

export function validateSelectedFiles(files: File[]): string | null {
  if (files.length === 0) {
    return "Select at least one PDF or TXT file.";
  }
  for (const file of files) {
    const lower = file.name.toLowerCase();
    const validExt = ALLOWED_EXTENSIONS.some((ext) => lower.endsWith(ext));
    if (!validExt) {
      return `"${file.name}" is not supported. Only .pdf and .txt files are allowed.`;
    }
    if (file.size === 0) {
      return `"${file.name}" is empty.`;
    }
    if (file.size > MAX_UPLOAD_BYTES) {
      return `"${file.name}" exceeds the ${MAX_UPLOAD_SIZE_MB} MB upload limit.`;
    }
  }
  return null;
}
