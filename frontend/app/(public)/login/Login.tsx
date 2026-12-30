"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { AuthPage, SignInForm } from "@/components/AuthForm";
import { ErrorNote, Input } from "@/components/ui";
import { api, BASE, safeNext, type Me } from "@/lib/api";

const ERRORS: Record<string, string> = {
  google: "Google sign-in did not finish. Try again.",
  no_account: "No CineOps account matches that Google address. Ask your admin to add you.",
};

export function Login() {
  const params = useSearchParams();
  const config = useQuery({ queryKey: ["auth-config"], queryFn: () => api<{ google: boolean }>("/auth/config") });
  return (
    <AuthPage title="Sign in">
      <div className="space-y-4">
        <ErrorNote error={ERRORS[params.get("error") ?? ""]} />
        <SignInForm label="Sign in" next={safeNext(params.get("next"))}
          submit={(form) => api<Me>("/auth/login", "POST", Object.fromEntries(form))}>
          <Input label="Email" name="email" type="email" autoComplete="username" required />
          <Input label="Password" name="password" type="password" autoComplete="current-password" required />
        </SignInForm>
        {config.data?.google && (
          <a href={`${BASE}/auth/google/login`} className="flex min-h-10 items-center justify-center rounded-sm border border-control text-sm font-medium hover:bg-raised">
            Continue with Google
          </a>
        )}
        <p><Link className="link" href="/forgot-password">Forgot your password?</Link></p>
      </div>
    </AuthPage>
  );
}
