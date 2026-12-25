import type { Metadata } from "next";

export const metadata: Metadata = { title: "Privacy" };

export default function Privacy() {
  return (
    <article className="prose-page max-w-prose py-14">
      <h1>Privacy</h1>
      <p className="mt-3 text-muted">This is what the software stores and where it sends it. Ask your production&apos;s admin how long they keep it and to have it removed.</p>
      <h2>What is stored</h2>
      <p>Your name, email, role, a hash of your password, and when each of your sessions was last used. Also what you do in the app: scenes, checks, overrides, uploads, assistant conversations and rehearsal transcripts.</p>
      <p>Admins can see an activity log of sign-ins and sensitive changes. Directors and admins can read rehearsal transcripts. Assistant conversations are shown only to you.</p>
      <h2>What goes to Google</h2>
      <p>AI features send Google Gemini what they need: the script, the scene, the video, your message, or your microphone audio during a live rehearsal. Rehearsal audio is not saved by this app; its transcript is. If you sign in with Google, Google tells us your name, email and account id.</p>
      <h2>What goes to Grafana</h2>
      <p>If your team connected Grafana, each safety check sends its scene number, result and reasons. No names are sent.</p>
      <h2>Cookies</h2>
      <p>One cookie keeps you signed in, and a second exists for a few minutes while you sign in with Google. There is no advertising or analytics tracking. Your theme and open production are remembered in your browser.</p>
    </article>
  );
}
