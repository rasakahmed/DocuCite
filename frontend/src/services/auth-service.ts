import { apiFetch } from "@/lib/api-client";
import type { AuthTokenResponse, UserProfile } from "@/types/api";

export const authService = {
  register: (payload: { email: string; full_name: string; password: string }) =>
    apiFetch<AuthTokenResponse>("/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  login: (payload: { email: string; password: string }) =>
    apiFetch<AuthTokenResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  logout: () =>
    apiFetch<{ message: string }>("/auth/logout", {
      method: "POST",
    }),

  me: () => apiFetch<UserProfile>("/auth/me"),
};
