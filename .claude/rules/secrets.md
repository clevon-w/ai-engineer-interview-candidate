# Secrets (always in force)

- Never read, print, echo, or copy `.env` or any `.env.*` file except
  `.env.example`. The real OpenRouter key exists only in `.env` and in the
  runtime environment.
- The application reads `OPENROUTER_API_KEY` from the environment at runtime;
  code and docs reference the variable name, never a value.
- Never commit anything matching `sk-or-` or a populated `OPENROUTER_API_KEY=`
  (commit-time hook scans staged content; CI re-scans).
- Diagnostics and logs must never include the key, even truncated.
