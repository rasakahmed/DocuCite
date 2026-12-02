"use client";

import { RegisterForm } from "@/components/auth/register-form";
import { useRegister } from "@/hooks/use-auth";

export default function RegisterPage() {
  const registerMutation = useRegister();

  return (
    <RegisterForm
      isPending={registerMutation.isPending}
      serverError={registerMutation.error ? registerMutation.error.message : null}
      onSubmit={(values) =>
        registerMutation.mutate({
          full_name: values.full_name,
          email: values.email,
          password: values.password,
        })
      }
    />
  );
}
