const banners = ["brace", "volume", "rain", "hole", "code", "lightning", "life", "stars"];
const last = {};

export default {
  async fetch(request, env) {
    const theme = { "/dark": "dark", "/light": "light" }[new URL(request.url).pathname];
    if (!theme) return new Response("Not found", { status: 404 });

    const fresh = banners.filter((banner) => banner !== last[theme]);
    const name = fresh[Math.floor(Math.random() * fresh.length)];
    last[theme] = name;
    const asset = await env.ASSETS.fetch(new URL(`/${name}-${theme}.webp`, request.url));
    const response = new Response(asset.body, asset);
    response.headers.set("Cache-Control", "no-cache, no-store, max-age=0");
    response.headers.delete("ETag");
    return response;
  },
};
