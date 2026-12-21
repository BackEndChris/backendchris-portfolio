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
3. **Projects.** Pokémon API and RouteWise are showcases without a hosted demo: check the summary, stack and GitHub address, leave "Website" empty (a filled "Website" adds a "Visit" link), and keep the sections short; any one filled section gives the project its own page. Say in one section, for example "Testing", that documentation, installation and local testing are in the repository. Write "Challenges" and "Lessons learned" in your own words, or empty them (empty sections are hidden). LARP Finance is a showcase like the other two (no "Website" link). Fill in the German texts as well. The YouTube walkthrough is optional: once a video exists, paste its address into "Video walkthrough (YouTube address)" on that project (youtube.com or youtu.be only); empty the field to remove it. It is shown as a plain link, never a player, and needs no German text.
4. **Experience, education, certifications.** Empty lists are hidden on the public site.
5. **Photo and preview image.**
6. Run the release check until it passes, then read every public page yourself:
   `sudo docker exec portfolio-app python -m app.release`
   It finds missing and placeholder content. It cannot tell whether what you wrote is true or whether it is test text without the marker, and it cannot see the legal pages.

## German
Every text a visitor reads has an English and a German input in the panel ("(English)" and "(German)"); the panel itself stays English. The two are saved independently: editing one language never changes the other.
- **Empty German text** is not translated yet. A new English project, job or category does **not** appear on the German site until you write at least some German for it, so adding English content never breaks the German pages. A project that is half translated shows the missing parts in English (marked for screen readers), and that German page stays out of search engines until it is complete. Lists show "German: complete / partial / pending".
- **Optional:** a German project or certificate title (empty: the English one is used), German search titles and descriptions (empty: a built-in German text), and any English field you intentionally leave empty needs no German.
- **A skill category** has one German name; write it on any skill in the category (all must agree).
- The release check lists every German text still missing: `sudo docker exec portfolio-app python -m app.release`. It is the to-do list until both languages are complete for the public launch.
- Legal pages are not edited in the panel. They exist in German (`/impressum`, `/datenschutz`) and English (`/legal-notice`, `/privacy-policy`).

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
