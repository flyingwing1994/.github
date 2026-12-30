# Dev-workflow

Bron van waarheid voor hoe alle projecten van flyingwing1994 via git en GitHub werken.
Geldt voor mensen én Claude. Laatst bijgewerkt: 30-12-2026.

## 1. Basis

- Geldt voor alles wat in git kan, ook nieuwe projecten. Claude stelt bij een nieuw project altijd een repo voor en adviseert privé of openbaar, met reden. Michiel beslist.
- **Nooit rechtstreeks naar `main`.** Elke wijziging gaat via een pull request. Op privé-repo's is dat een harde afspraak (geen GitHub Pro); op openbare repo's ook technisch afgeschermd.
- Claude doet al het git- en GitHub-werk: issue, branch, commits, push, PR.
- Commando's op machines (ssh, `pct`, `qm`, Home Assistant) vallen buiten deze workflow en blijven bij Michiel.

## 2. Issues = de todo-lijst

Elke wijziging begint met een issue, ook kleine.

1. Michiel meldt een idee of bug.
2. Claude vraagt door tot het sjabloon gevuld kan worden (triage):
   - Wanneer moet het idealiter klaar zijn? Vaste datum?
   - Wat gebeurt er als het niet gebeurt?
   - Voor wie: Michiel, Shirley, vrienden, gasten?
   - Is er een workaround?
3. Claude stelt een prioriteit voor met onderbouwing. Michiel bevestigt of past aan.
4. Claude maakt het issue aan. Het komt automatisch op het bord.

**Sjablonen:** `klein` (wat, waarom), `bug` en `feature` (uitgebreid, met triage). Maakt Claude een issue via de API, dan volgt de tekst dezelfde kopjes als het sjabloon, met `### Prioriteit` gevolgd door precies `Urgent`, `Hoog`, `Middel` of `Laag`. De bord-Action leest dat veld.

**Prioriteit:** Urgent (iets is stuk of er is een harde datum) · Hoog · Middel · Laag.

**Bord:** één GitHub Project over alle repo's.

| Kolom | Betekenis |
| --- | --- |
| Idee | Nog niet compleet, triage-info ontbreekt |
| Gepland | Triage klaar, prioriteit bevestigd |
| Bezig | Er is een branch/PR |
| In review | PR wacht op Michiel (risicovlag) |
| Klaar | Gemerged, issue gesloten |

Het overzicht (in review, urgent, top van Gepland) geeft Claude alleen op verzoek.

**Labels:** zie `labels.yml`.

## 3. Branches, commits en PR's

- **Branch:** `type/issuenummer-omschrijving`, bijv. `feat/12-team-codes`, `fix/15-login-crash`, `docs/18-readme-ip-plan`.
- **Taal:** Nederlands, met Engelse Conventional-Commits-voorvoegsels: `feat:`, `fix:`, `docs:`, `chore:`, `test:`, `refactor:`.
  Voorbeeld: `feat: team-codes opnieuw genereren bij laden (#12)`.
- **Merge:** altijd squash. Eén commit per PR op `main`, met het PR-nummer. Branch wordt daarna verwijderd.
- **PR-beschrijving:** volgens `pull_request_template.md`: issue-koppeling, samenvatting in gewoon Nederlands, technische wijzigingen, zo getest, docs, risico.

## 4. Checks op elke PR

_Herzien 04-12: alleen wat nodig is voor projecten op de eigen thuisserver. Snel groen en automatisch mergen is de norm; een check die vaak vals alarm geeft, hoort er niet in._

| Groep | Checks |
| --- | --- |
| Veiligheid | Geheimen-scan (Gitleaks); kwetsbare packages via Dependabot-alerts, niet in de PR |
| Kwaliteit | YAML-lint, lint/format, build, tests – in één job |
| Server | Docker-image bouwen, alleen als Dockerfile, compose of dependencies wijzigen |
| Proces | Vaste risicoregels; issue-koppeling en Markdown-links alleen als waarschuwing |
| Review | Claude-review alleen bij het label `risico` |

- **Runner:** checks van privé-repo's draaien op de eigen runner thuis, die van openbare repo's gratis bij GitHub. Zo kost niets Actions-tegoed (#52). Zie [`CHECKS.md`](CHECKS.md#runner).
- **Tests:** verplicht in code-repo's, na eenmalig een testbasis-issue per repo (tot dan alleen waarschuwing). Config/docs-repo's: automatische checks (YAML, HA-config, links) plus een verplicht "zo getest"-blok.
- Repo's roepen de centrale checks aan en kunnen eigen checks toevoegen. Technische uitwerking: [`CHECKS.md`](CHECKS.md).

## 5. Risico en mergen

Een PR krijgt het label `risico` als **een** van deze twee iets vindt:

**Vaste regels** — de PR raakt (nummers blijven gelijk; 2, 7 en 8 zijn op 04-12 geschrapt):
1. `.github/workflows/`
3. geheimen, auth of login
4. database-schema's of migraties
5. deploy- of infraconfig (Dockerfile, compose, tunnel, netwerk)
6. grote versiesprongen van packages (een nieuw package alleen is geen vlag meer)

**Claude zelf** — zet `risico` als hij bij het werk iets riskants ziet dat de regels niet vangen (bijv. login-code in een gewoon bestand). Alleen dan draait de Claude-review.

| Situatie | Wat gebeurt er |
| --- | --- |
| Geen vlag, checks groen | Automatisch gemerged (of door Claude), meestal binnen 1–2 minuten |
| Wel een vlag | Claude-review draait en zet bovenaan de PR in gewoon Nederlands wat er verandert, wat het risico is en wat Claude adviseert. Michiel merget zelf. Code lezen is niet nodig. |

De second opinion is op 04-12 geschrapt: bij een vlag beslist Michiel toch zelf.

## 6. Dependencies

| Soort | Aanpak |
| --- | --- |
| Gewone updates | Wekelijks gebundeld, 7 dagen wachttijd, automatisch mergen bij groen |
| Beveiligingsupdates | Direct, prioriteit Urgent, automatisch mergen bij groen |
| Grote versiesprong | Vlag |

## 7. Geheimen

Tokens en wachtwoorden komen nooit in git of in een chat. Michiel plaatst ze zelf als GitHub-secret. Claude ziet de waarde nooit.

## 8. Waar Claude werkt: lokaal of cloud

Waar Claude werkt maakt voor de checks niet uit: beide pushen een branch en openen een PR; checks, review, auto-merge en bord starten altijd via GitHub. Bij privé-repo's draaien ze op de eigen runner; staat de server uit, dan wachten ze.

| | Cloud | Lokaal (pc van Michiel) |
| --- | --- | --- |
| Werkt door als de pc uit is | ja | nee |
| Thuisnetwerk (ssh, Proxmox, HA, printer, MCP's) | nee | ja |
| Regels | `CLAUDE.md` van de repo | globale `CLAUDE.md` + skill `dev-workflow` + `CLAUDE.md` van de repo |
| Gebruiken voor | yaniv-scorekeeper, fotospel, feest, gopro-pipeline, .github | homelab-config, klipper-config |

**De pc mag slapen.** Heeft werk vanaf afstand de pc nodig (niet-gecommit werk, of iets dat alleen daar staat), doe het dan via de computer `lxc-claude` (op claude.ai te kiezen): die wekt de pc, houdt hem wakker en kan bij de map met projecten (alleen bestanden, geen programma's of git op de pc). Een gewone cloudsessie kan niet bij de pc: kies `lxc-claude`, of maak een issue met label `lokaal`. Uitleg: `docs/claude-lxc.md` in homelab-config.

Daarom krijgt elke repo in zijn eigen `CLAUDE.md` de regel: *"Volg `WORKFLOW.md` en `skills/dev-workflow/SKILL.md` uit flyingwing1994/.github."* Zo gelden de afspraken in beide soorten sessies.
