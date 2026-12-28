# Security

Report vulnerabilities privately to the maintainer through the GitHub
profile. Do not open a public issue for a security problem.

The MCP surface is read-only and guards against server-side request
forgery: HTTPS only, no credentials in URLs, private, loopback,
link-local, reserved and internal hosts refused, DNS answers checked
and redirects revalidated. If you find a way past that guard, report
it privately with a minimal reproduction against a host you control.
