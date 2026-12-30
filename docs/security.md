# Security

What is protected, how, and what is not. Nothing here has been reviewed or penetration
tested by anyone outside the project.

## Accounts

- Passwords are stored as bcrypt hashes, 8 to 72 bytes.
- Sign-in returns a signed token that lasts an hour (`ACCESS_TOKEN_EXPIRE_MINUTES`).
- A suspended account is refused on its next request.
- Changing the password (**Account**, or `POST /auth/password`) ends every session and
  returns a new token to the one that asked.
- An unknown email and a wrong password get the same answer, taking about as long.
- Administrators can only be created on the server.

## Password guessing

Within 15 minutes, one address may try five wrong passwords for an account and thirty in
all. Then it gets 429 with `Retry-After`. The same applies to the current password when
changing it. A correct password clears that account's count.

There is no limit on an account across addresses, so that a stranger cannot lock its owner
out. The counts are held in memory: they reset on restart, and each instance of the API
would count separately.

The address comes from the web server, which overwrites `X-Forwarded-For` with the address
it sees. The API believes that header from anyone who reaches it, which is why Compose
publishes its port to this machine only. **Behind a further proxy or load balancer, every
visitor would appear to be that proxy** and share one limit, until the web server is told
to trust it.

## Data

- Every record is checked against the signed-in account; another account's record answers
  as not found.
- Request bodies reject unknown fields. Database queries are parameterised.
- API answers are marked `no-store`.
- The web server sends a content security policy, refuses framing and content sniffing,
  and sends no referrer.
- [Logs](monitoring.md) leave out bodies, query strings and exception messages.

## Not done

- **No HTTPS.** The application serves plain HTTP. A public deployment needs TLS in front
  of it, and `Strict-Transport-Security` added there.
- No password reset, email verification, two-factor sign-in or refresh tokens.
- The web client keeps the token in `localStorage`, where any script running on the page
  could read it.
- Signing out forgets the token in the browser but does not cancel it; it lapses within the
  hour, or at once on a password change.
- Registering reveals whether an email already has an account, and registration itself is
  not limited.
- No automated dependency or secret scanning in CI.
