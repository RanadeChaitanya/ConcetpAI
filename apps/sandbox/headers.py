"""Headers a simulation document is served with (spec Section 14.5), also inside the sandbox."""

CDN_HOSTS = ("cdn.jsdelivr.net", "cdnjs.cloudflare.com")
CSP = (
    "default-src 'none'; "
    "script-src 'unsafe-inline' https://cdn.jsdelivr.net https://cdnjs.cloudflare.com; "
    "style-src 'unsafe-inline'; img-src data: blob:; connect-src 'none'; "
    "frame-ancestors 'self'; sandbox allow-scripts"
)
SIM_HEADERS = {
    "Content-Security-Policy": CSP,
    "X-Content-Type-Options": "nosniff",
    "Cache-Control": "public, max-age=31536000, immutable",
}
