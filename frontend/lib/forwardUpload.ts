/**
 * Streams an upload to the API. The rewrite in next.config.ts copies request bodies into memory and
 * cuts them off at 10 MB, so files go through this instead.
 */
export async function forwardUpload(request: Request): Promise<Response> {
  const { pathname, search } = new URL(request.url);
  const headers = new Headers();
  for (const name of ["cookie", "content-type", "content-length", "origin", "x-requested-with", "x-forwarded-for", "user-agent"]) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }
  const response = await fetch(process.env.API_URL + pathname.replace(/^\/backend/, "") + search, {
    method: "POST", headers, body: request.body, duplex: "half", signal: request.signal, cache: "no-store",
  } as RequestInit);
  return new Response(response.body, { status: response.status, headers: { "content-type": response.headers.get("content-type") ?? "application/json", "cache-control": "no-store" } });
}
