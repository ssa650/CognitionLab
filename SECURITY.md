# Responsible use

Use trusted source checkouts, models, local endpoints and datasets only.
Run as an unprivileged user. Keep logs private and outside version control.
Live providers may retain prompts and charge for requests. Set external
account limits, use scoped keys in environment variables and send no personal
or confidential data. A token estimate cannot guarantee a final invoice.

Report a suspected security issue privately to the repository maintainer
using GitHub's private reporting channel if enabled. Avoid public disclosures
containing logs, keys, participant data or reproduction secrets.

The workstation is a single-user loopback service without login or transport
encryption. Do not port-forward it, run it on shared infrastructure or grant
untrusted local processes access. Use a dedicated server without live
authorizations for sensitive offline studies. Mutating requests require JSON
and a custom header. Host and browser origin checks limit cross-site access.
Local programs can still invoke the API. Model IDs passed to serve authorize
runs for that server's lifetime. Keep the launch environment trusted.
Do not import arbitrary database files, symlinks or shared run directories.

The software records stimulus text, actions and outcomes. The LongMemEval
adapter can place private content in logs and prompts, including choices from
other records. Never push a run directory or use personal data without
authorization. Diagnostic exports are plaintext. Review everything before
sharing. The CI secret-pattern check is limited to common formats.
