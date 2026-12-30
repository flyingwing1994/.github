# Centrale checks en auto-merge

Hoe de checks uit [WORKFLOW.md §4 en §5](WORKFLOW.md#4-checks-op-elke-pr) technisch werken, en hoe een repo ze aanroept.

## Aansluiten

1. Kopieer [`templates/pr.yml`](templates/pr.yml) naar `.github/workflows/pr.yml` in de repo.
2. Vul de commando's in (zie hieronder). Leeg laten wat niet van toepassing is.
3. Eigen checks van de repo (zoals de HA-checks van homelab-config) komen als extra job in hetzelfde bestand, en in de `needs` van `automerge`.
4. Zet de repo-instellingen (zie [Instellingen per repo](#instellingen-per-repo)).

Titel of tekst van een PR aanpassen start de checks en de review niet opnieuw en breekt een lopende run niet af; alleen een andere basisbranch doet dat wel (`edited` in `pr.yml`). Eigen jobs zonder `needs: [checks]` krijgen daarvoor dezelfde `if` als `checks`.

De repo verwijst naar `@main`. Een wijziging aan de centrale checks geldt dus meteen overal; zo'n PR krijgt altijd het label `risico` en wordt eerst op een testbranch van yaniv-scorekeeper geprobeerd.

## Invoervelden

| Veld | Betekenis | Voorbeeld |
| --- | --- | --- |
| `node-version` | Node installeren | `"22"` |
| `python-version` | Python installeren | `"3.12"` |
| `install` | Afhankelijkheden installeren (vóór lint/build/test) | `npm ci` |
| `lint` | Lint/format-check | `npm run lint` |
| `build` | Build | `npm run build` |
| `test` | Tests | `npm test` |
| `tests-verplicht` | `true` zodra het testbasis-issue klaar is | `false` |
| `docker-build` | `true` als de repo een Dockerfile heeft die op de server draait | `false` |
| `docker-context` | Map met de Dockerfile | `"."` |

## Checks

Elke repo krijgt dezelfde check-namen, zodat de lijst verplichte checks overal gelijk is.

_Herzien 04-12: van ±12 jobs naar 3 (+ review alleen bij risico). Minder Actions-minuten, geen wachten op een review bij gewone PR's, minder vals alarm._

| Check | Wat | Blokkeert |
| --- | --- | --- |
| `checks / basis` | Gitleaks over **alle commits** van de PR (waarden gemaskeerd) + de vaste risicoregels (zet `risico`). Ontbrekende issue-koppeling = waarschuwing | Alleen bij een geheim |
| `checks / kwaliteit` | YAML-lint (eigen `.yamllint`, anders de ruime standaard), `install`, `lint`, `build`, `test` in één job. Interne Markdown-links = waarschuwing. Leeg test-commando = waarschuwing, tot `tests-verplicht: true` | Ja |
| `checks / docker` | Bouwt de image (zonder push) als `docker-build: true` **en** de PR een Dockerfile, compose of dependencies wijzigt; anders overgeslagen (build/test dekken de code) | Ja |
| `review / claude` | Claude-review, **alleen bij het label `risico`**; anders overgeslagen (= groen) | Bij BLOKKEREND of geen oordeel |
| `automerge / automerge` | Merget als alles groen is en er geen `risico`-label is | — |

Geschrapt op 04-12: `semgrep` (veel ruis, weinig vangst bij kleine eigen apps), `dependencies` (werkte alleen op openbare repo's; Dependabot-alerts doen hetzelfde), `docs` als blokkade, `lint`/`build`/`test` als drie aparte runners, `review / second-opinion`.

Dependabot-PR's hoeven geen issue te koppelen.

## Runner

Privé-repo's mogen geen Actions-tegoed gebruiken (besluit Michiel 30-12, #52: in december ging het hele gratis tegoed van ±2.000 minuten op). Elke job kiest daarom zelf waar hij draait:

```yaml
runs-on: ${{ github.event.repository.private && vars.RUNNER || 'ubuntu-latest' }}
```

| Repo | Variabele `RUNNER` | Draait op | Kosten |
| --- | --- | --- | --- |
| Openbaar | maakt niet uit | GitHub | gratis |
| Privé | `thuis` | eigen runner (homelab-config, `docs/ci-runner.md`) | geen tegoed |
| Privé | leeg | GitHub | **tegoed** |

- Eigen jobs van een privé-repo gebruiken **dezelfde regel**. Nooit een kale `ubuntu-latest`, en geen `windows-latest` of `macos-latest`.
- Aanzetten: `gh variable set RUNNER --body thuis -R flyingwing1994/<repo>`. Terug: `gh variable delete RUNNER -R flyingwing1994/<repo>`. Een nieuwe privé-repo moet ook in de lijst op de runner staan, anders blijven jobs wachten.
- Een openbare repo komt nooit op de eigen runner: vreemde code hoort niet op het thuisnetwerk. Wordt een privé-repo openbaar, haal hem dan ook uit de lijst op de runner.
- De runner moet **elke job in een nieuwe, weggegooide omgeving** draaien, met een eigen Docker en zonder toegang tot het thuisnetwerk. Anders kan een kwaadaardig package uit de ene job bij de tokens van de volgende.
- Staat de server uit, dan wachten de jobs (GitHub breekt ze na 24 uur af). Daarna: *Re-run all jobs*.
- Houd het budget voor Actions op $0: dan kan een vergeten job nooit geld kosten.

## Vaste risicoregels

`ci/risico.py` zet het label `risico` als de PR (nummers gelijk gehouden; 2, 7 en 8 geschrapt op 04-12):

1. `.github/workflows/` raakt;
3. geheimen, auth of login raakt (op bestandsnaam, bijv. `auth/`, `.env*`, `*secret*`, `*.key`);
4. database-schema's of migraties raakt (`migrations/`, `*.sql`, `schema.prisma`, …);
5. deploy- of infraconfig raakt (`Dockerfile`, `compose*.yml`, `*.tf`, tunnel/nginx/netwerk, …);
6. een grote versiesprong maakt (`package.json`, `requirements*.txt`, `pyproject.toml`; bij 0.x telt een minor-sprong als groot). Een nieuw package alleen geeft geen vlag meer.

De regels kijken naar bestandsnamen en packagelijsten. Ziet Claude bij het werk iets riskants dat de regels niet vangen (bijv. login-code in een gewoon bestand), dan zet hij zelf `risico`; dan draait ook de review. Het script zet het label alleen; weghalen doet Michiel.

## Claude-review

`review.yml` draait **alleen bij het label `risico`** (job `review / poort` leest de labels; anders worden alle review-jobs overgeslagen). Hij draait via het Pro-account van Michiel (secret `CLAUDE_CODE_OAUTH_TOKEN`, per repo geplaatst). Claude draait in een job met **alleen leesrechten** (`review / analyse`): PR, diff, gekoppeld issue, bestanden. Commentaar, label en PR-tekst zet `ci/review.py` in een aparte job zonder Claude (`review / claude`); alleen die is een verplichte check. Bevat Claude's uitvoer het token of iets wat op een token lijkt, dan wordt niets geplaatst en is de check rood.

Vaste criteria: correctheid (doet het wat het issue vraagt), beveiliging, tests, documentatie, scope ten opzichte van het issue, en inhoudelijk risico. Daarnaast leest Claude de `CLAUDE.md` van de repo en, als die bestaat, `.github/review.md` met extra criteria van die repo.

| Oordeel | Check | Gevolg |
| --- | --- | --- |
| OK | Groen | Auto-merge mag door |
| RISICO | Groen | Label `risico`; bovenaan de PR in gewoon Nederlands wat er verandert, het risico en het advies; Michiel merget zelf |
| BLOKKEREND | Rood | Commentaar met wat er eerst moet gebeuren |
| Geen oordeel | Rood | Fail-closed (bijv. token ontbreekt of verlopen) |

- **Zelfde commit** wordt niet opnieuw gereviewd (bijv. na het wisselen van de basisbranch): het oordeel uit het eerdere commentaar wordt hergebruikt. Opnieuw laten reviewen: verwijder het review-commentaar en draai de job opnieuw.
- **Dependabot-PR's** worden overgeslagen (Dependabot kan niet bij het token). Grote sprongen krijgen via de vaste regels toch `risico`.
- **Tegoed:** elke review gebruikt het Pro-tegoed van Michiel, gedeeld met zijn eigen gebruik van Claude. De review draait daarom alleen bij `risico` en pas als de checks groen zijn.

## Auto-merge

`automerge.yml` draait als laatste job, pas als alle jobs in `needs` geslaagd zijn. Hij merget **niet** bij:
het label `risico`, een draft-PR, een PR vanaf een fork, of een auteur die niet de eigenaar of Dependabot is.

Na groen: **squash-merge** van precies het geteste commit. Op openbare repo's dwingt de ruleset daarnaast de verplichte checks af (GitHub weigert de merge anders); op privé-repo's (geen Pro) is "nooit rechtstreeks naar main" een afspraak.

Daarna sluit de auto-merge zelf de gekoppelde issues (`Closes #nr`) en verwijdert hij de branch: GitHub doet dat niet als het workflow-token mergt. Daarom heeft de job `automerge` ook `issues: write` nodig in `pr.yml`.

De merge gebeurt met het workflow-token. Let op: zo'n merge start **geen** nieuwe workflows op `main` (bijv. een deploy bij een push naar `main`). Een repo die dat nodig heeft, meldt dit in een issue.

## Instellingen per repo

**Snelst: [`scripts/repo-inrichten.ps1`](scripts/repo-inrichten.ps1)**, lokaal door Michiel gedraaid (Claude kan repo-instellingen en secrets niet wijzigen, en ziet secrets nooit). Het script zet alles hieronder in één keer, voor een of meer repo's, en vraagt de twee tokens verborgen:

Script ophalen (via de GitHub-API, zodat je nooit een verouderde versie uit een cache krijgt):

```powershell
Invoke-WebRequest -Headers @{Accept='application/vnd.github.raw'} https://api.github.com/repos/flyingwing1994/.github/contents/scripts/repo-inrichten.ps1 -OutFile "$HOME\repo-inrichten.ps1"
```

Gebruik (in PowerShell: `powershell -ExecutionPolicy Bypass -File "$HOME\repo-inrichten.ps1" …`):

```powershell
# eenmalig: winget install GitHub.cli ; gh auth login
.\scripts\repo-inrichten.ps1 -Repos yaniv-scorekeeper
.\scripts\repo-inrichten.ps1 -Repos fotospel,feest -GeenSecrets   # secrets niet opnieuw zetten
.\scripts\repo-inrichten.ps1 -Repos feest -Onthoud            # tokens versleuteld onthouden (DPAPI, buiten elke repo)
.\scripts\repo-inrichten.ps1 -Repos .github,feest -NieuweTokens   # na een nieuw token: opnieuw vragen en bewaren
```

Opnieuw draaien is veilig. Met `-Onthoud` staan de tokens versleuteld met het Windows-account van Michiel in `$HOME\.repo-inrichten\tokens.xml` (nooit in een repo, nooit als platte tekst); volgende runs vragen dan niets meer. Wat het script zet, staat hieronder (ook om met de hand te doen of na te kijken). Settings → General → Pull Requests:

- Allow merge commits: **uit**
- Allow squash merging: **aan**, standaardbericht *Pull request title and description*
- Allow rebase merging: **uit**
- Always suggest updating pull request branches: **aan**
- Allow auto-merge: **aan**
- Automatically delete head branches: **aan**

Alle repo's, Settings → Secrets and variables → Actions → New repository secret:

- `CLAUDE_CODE_OAUTH_TOKEN`: het token uit `claude setup-token` (Michiel plaatst het zelf; Claude ziet de waarde nooit)

Alle repo's, Settings → Advanced Security:

- *Dependency graph*: **aan** (nodig voor Dependabot-alerts)
- *Dependabot alerts* en *Dependabot security updates*: **aan** (WORKFLOW.md §6: beveiligingsupdates direct)

Alleen openbare repo's, extra:

- Settings → Rules → Rulesets: ruleset op `main` met *Restrict deletions*, *Block force pushes*, *Require a pull request before merging* (0 goedkeuringen) en *Require status checks to pass* met `checks / basis`, `checks / kwaliteit`, `checks / docker` en `review / claude` (een overgeslagen job telt als geslaagd). Na 04-12: `repo-inrichten.ps1` opnieuw draaien voor openbare repo's, anders wachten PR's op checks die niet meer bestaan.
- Settings → Advanced Security: *Secret Protection* en *Push protection* aan.

Labels: die uit [`labels.yml`](labels.yml); ongebruikte standaardlabels van GitHub worden verwijderd.

## Versies

- Externe actions zijn gepind op een commit-SHA; Dependabot houdt ze bij (`.github/dependabot.yml`).
- yamllint staat in `ci/requirements-lint.txt`; Dependabot houdt het bij.
- Gitleaks staat met versie en checksum in `checks.yml`. `gitleaks-versie.yml` kijkt maandelijks (7 dagen wachttijd) en opent een issue met de nieuwe waarden; de PR maak je zelf (`GITHUB_TOKEN` mag geen workflowbestanden wijzigen).
- Krijgt een privé-repo echte packagebestanden (lockfiles), dan voegen we daar OSV-Scanner toe, omdat `dependency-review-action` op privé-repo's niet werkt.

## Bord

Eén GitHub Project op het account van Michiel, met alle issues uit alle repo's (WORKFLOW.md §2). Elke repo roept `bord.yml` aan via [`templates/bord.yml`](templates/bord.yml); het script is `ci/bord.py`.

| Gebeurtenis | Wat het bord doet |
| --- | --- |
| Issue geopend, bewerkt of heropend | Op het bord; veld *Prioriteit* uit `### Prioriteit`. Verplichte sjabloonvelden en prioriteit ingevuld → **Gepland**, anders **Idee** + label `wacht-op-info`. Alleen zolang het kaartje in Idee of Gepland staat. |
| PR met `Closes #nr` (geopend, bewerkt, label) | Dat issue → **Bezig**; met label `risico` → **In review**. Nooit terug uit Klaar. |
| Issue gesloten of PR gemerged | → **Klaar**, via de ingebouwde workflows van het Project (geen eigen code). |
| Handmatig gestart (*Run workflow* of `gh workflow run bord.yml -R <repo>`) | Backfill: alle open issues van eigenaar/collaborators op het bord, als bij "bewerkt". Een kaartje in **Gepland** gaat dan nooit terug naar Idee en krijgt geen label. |

- Welke velden verplicht zijn, leest het script uit de centrale issue-sjablonen (`.github/ISSUE_TEMPLATE/`).
- Prioriteit komt uit `### Prioriteit`; staat die er niet, dan telt ook een losse regel `Prioriteit: Hoog` (oudere issues).
- PR's van Dependabot en vanaf forks worden overgeslagen (Dependabot krijgt geen secrets en sluit geen issues).
- Labels die een workflow zet (zoals `risico` door de checks of de review), starten geen nieuwe workflows. Daarom werkt de PR-workflow het bord na de review nog eens bij.
- Tokens: het bord wordt bijgewerkt met `PROJECT_TOKEN` (classic, alleen `project`-scope, door Michiel per repo als secret geplaatst). De repo zelf lezen en het label `wacht-op-info` zetten gebeurt met het gewone workflow-token.

### Bord inrichten (eenmalig, Michiel)

1. github.com → je profiel → **Projects → New project → Board**, naam bijv. `Werk`.
2. Veld **Status** (bestaat al): opties exact `Idee`, `Gepland`, `Bezig`, `In review`, `Klaar`.
3. Nieuw veld **Prioriteit**, type *Single select*: opties exact `Urgent`, `Hoog`, `Middel`, `Laag`.
4. Project → **Workflows**: *Item closed* → Status `Klaar` en *Pull request merged* → Status `Klaar` aan; *Auto-add* uit (dat doet de Action).
5. Token: Settings → Developer settings → **Tokens (classic)** → alleen scope `project`, met een vervaldatum; als secret `PROJECT_TOKEN` in elke repo.
