"use client";

import { AuthPage, SignInForm } from "@/components/AuthForm";
import { Input } from "@/components/ui";
import { api, type Me } from "@/lib/api";

export function SetPassword() {
  return (
    <AuthPage title="Choose a password">
      <SignInForm label="Save and sign in" next="/dashboard" submit={async (form) => {
        // The token sits after '#', which browsers never send to a server.
        const token = location.hash.slice(1);
        if (token.length < 20) throw new Error("This link is incomplete. Open it again from your invitation.");
        if (form.get("password") !== form.get("repeat")) throw new Error("The two passwords are different.");
        return api<Me>("/auth/set-password", "POST", { token, password: form.get("password") });
      }}>
        <Input label="New password" name="password" type="password" autoComplete="new-password" minLength={12} maxLength={128} required hint="12 characters or more. A few unrelated words work well." />
        <Input label="Repeat it" name="repeat" type="password" autoComplete="new-password" required />
      </SignInForm>
    </AuthPage>
  );
}
