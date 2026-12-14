# Admin runbook

For the owner. Commands are for the server; on your own computer replace `sudo docker exec -it portfolio-app` with `docker compose -f compose.dev.yml exec app`.

## First setup
1. `ADMIN_SECRET_KEY` must be set in the server's `.env` (32 characters or more). Keep a copy somewhere safe and off the server.
2. `sudo docker exec -it portfolio-app python -m app.admin setup`: email, a password of at least 12 characters, then add the printed key to your authenticator app and type the code it shows.
3. Store the 10 recovery codes in a password manager or on paper, not on the server. Each works once.
4. Open `https://backendchris.dev/admin`.

## First content, in this order
1. **Profile and site text.** Replace or empty every `[PLACEHOLDER]` text. The page saves only when every field is valid, so the placeholder LinkedIn address must be replaced or emptied first.
2. **Skills.** Delete the placeholder skill and add your own.
3. **Projects.** In Pokémon API and RouteWise, write "Challenges" and "Lessons learned" in your own words, or empty them (empty sections are hidden). Check the descriptions and GitHub links.
4. **Experience, education, certifications.** Empty lists are hidden on the public site.
5. **Photo and preview image.**
6. Run the release check until it passes, then read every public page yourself:
   `sudo docker exec portfolio-app python -m app.release`
   It finds missing and placeholder content. It cannot tell whether what you wrote is true or whether it is test text without the marker, and it cannot see the legal pages.

## Everyday use
Saved changes are public at once. A deleted entry cannot be undone in the panel (only from a backup). Lists are ordered by their number. A project's address (`/projects/...`) cannot be changed. You are logged out after 1 hour without activity, or 12 hours.

## When something goes wrong
| Problem | Do |
|---|---|
| Lost phone | Log in with a recovery code, then run the setup again (it asks to replace the account) |
| Lost password, or no codes left | Run the setup again on the server |
| "Too many attempts" | Wait 15 minutes |
| The code is always refused | Check the clock on the phone and the server; after a change of `ADMIN_SECRET_KEY`, run the setup again |
| Someone may know your password or cookie | Run the setup again: it ends every session |
| Switch the panel off | `sudo docker exec -it portfolio-app python -m app.admin disable` |
