"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { AuthPage } from "@/components/AuthForm";
import { Button, ErrorNote, Input, Result } from "@/components/ui";
import { api } from "@/lib/api";

export function ForgotPassword() {
  const config = useQuery({ queryKey: ["auth-config"], queryFn: () => api<{ email: boolean }>("/auth/config") });
  const request = useMutation({
    mutationFn: (email: string) => api<{ message: string }>("/auth/forgot-password", "POST", { email }),
  });
  return (
    <AuthPage title="Reset your password">
      <Result of={config}>
        {({ email }) => !email ? (
          <p>This site cannot send email. Ask your admin for a new sign-in link: they can create one under Admin, People.</p>
        ) : request.data ? <p role="status">{request.data.message} It works for one hour.</p> : (
          <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); request.mutate(String(new FormData(e.currentTarget).get("email"))); }}>
            <Input label="Email" name="email" type="email" autoComplete="username" required />
            <ErrorNote error={request.error} />
            <Button type="submit" className="w-full" busy={request.isPending}>Send reset link</Button>
          </form>
        )}
      </Result>
    </AuthPage>
  );
}
