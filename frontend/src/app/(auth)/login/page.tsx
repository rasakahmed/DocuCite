"use client";

import { LoginForm } from "@/components/auth/login-form";
import { useLogin } from "@/hooks/use-auth";

export default function LoginPage() {
  const login = useLogin();

  return (
    <LoginForm
      isPending={login.isPending}
      serverError={login.error ? login.error.message : null}
      onSubmit={(values) => login.mutate(values)}
    />
  );
}
