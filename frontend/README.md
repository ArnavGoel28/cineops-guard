# CineOps Guard website

Setup is in the [main README](../README.md).

- `app/(public)`: landing, sign-in, terms and privacy. `app/(app)`: everything behind sign-in.
- `components/ui.tsx` and `app/globals.css`: the design system. Status colours always come with a word.
- `lib/api.ts`: types and the only place that calls the API. `lib/hooks.ts`: shared data and permissions.
- `API_URL` is fixed when the site is built. It defaults to `http://localhost:8080`.
