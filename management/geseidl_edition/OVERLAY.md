# Geseidl Edition — Overlay Framework

> Customizările Geseidl pentru Mail-in-a-Box, ca **addon (overlay)** peste un upstream curat.
> Scop: păstrăm codul upstream recognoscibil și relația de contribuție activă. Forkul are
> diferențe deliberate și nu pretinde aliniere100%. Integrăm schimbări upstream evaluate,
> testăm, apoi reaplicăm overlay-ul; fără pull/merge global automat în producție.
> Corecțiile generale se pregătesc separat pentru upstream, fără dependență de edition.
> Politicile locale și canalele opționale de versiuni rămân în pachetul Geseidl (MIAB-12).

---

## De ce overlay și nu fork divergent

Varianta veche (`geseidl-edition` branch) edita inline fișierele upstream — ~200 linii
împrăștiate doar în `status_checks.py`. Rezultat: **conflicte de merge la fiecare upgrade**.

Overlay-ul inversează raportul:

- **Cod upstream**: rămâne neatins (sau atins minim, în blocuri marcate `# >>> GESEIDL ... # <<< GESEIDL`).
- **Cod Geseidl**: în pachete proprii (`management/geseidl_edition/`, `setup/geseidl_edition/`),
  care nu intră niciodată în conflict cu upstream.
- **Marker + manifest** (`.geseidl-edition`): dacă există, applier-ul aplică zonele active.

Reaplicare = rulezi două appliers idempotente; ele reinserează hook-urile mici și
re-rulează delta-urile de provisioning. Logica grea nu se atinge.

---

## Componente

```
.geseidl-edition                       # MANIFEST + MARKER (la radacina repo / /root/mailinabox)
management/geseidl_edition/            # overlay RUNTIME (Python, hooks in daemon/management)
  __init__.py
  manifest.py                          # citeste .geseidl-edition (zone active, upstream_base)
  engine.py                            # normalizeaza rezultatele check + ruleaza procesoarele de zona
  dnsutil.py                           # interogari DNS PUBLIC (1.1.1.1/8.8.8.8) + HTTP live + TLS
  apply_overlay.py                     # applier idempotent: insert/remove/status/selftest hooks
  zones/
    __init__.py                        # registry zone runtime
    status.py                          # zona status: re-verificare check-uri + badge versiune
  OVERLAY.md                           # acest document
setup/geseidl_edition/                 # overlay PROVISIONING (shell/config, rulat dupa setup upstream)
  apply_setup_overlay.sh               # applier idempotent pe zone (spam/mail/dns/web/ssl)
```

### Manifest `.geseidl-edition`

```yaml
edition: geseidl
upstream_base: v75          # versiunea upstream pe care e bazat overlay-ul
upstream_commit_reviews: 86d78e9, e64f88b  # SHA-uri evaluate pentru comparatia curenta
zones:                      # zone active (runtime si/sau provisioning)
  - status
  # - spam      (de migrat)
  # - mail      (de migrat)
  # - dns       (de migrat)
  # - web       (de migrat)
  # - ssl       (de migrat)
```

Prezența fișierului = overlay activ. Lista `zones` decide ce se aplică.

---

## Harta zonelor (inventar complet)

Toate customizările Geseidl, grupate. Sursă: feature branches existente + check-uri noi.

| Zonă | Conținut | Tip | Status |
|------|----------|-----|--------|
| **status** | badge versiune fork, NS/glue/resolve/MX/DNSSEC re-verificate public, site-live, MTA-STS real, **Spamhaus DQS**, backup extern | runtime | **implementat (v0.2.0)** |
| **dns** | resolver → `127.0.0.1` (bind9 local) + spamhaus exception zones, idempotent, verify+rollback | provisioning (bind9) | **implementat (v0.2.0)** |
| **ssl** | cert-provisioning resolve-check pe DNS public (patch idempotent) | provisioning (patch) | **implementat (v0.4.0)** |
| **mail** | arhiva email (`always_bcc`) cod-gestionată din settings.yaml + **restricție acces IMAP per-cont la source IP** (Dovecot `allow_nets`, tabel sidecar `geseidl_imap_restrictions` + CLI `imap_restrict.py`) + monitor agregate DMARC (mailbox tehnic dedicat, alertă către operator numai la probleme) | provisioning | **implementat (v0.5.0 / allow_nets v0.9.0 / DMARC v0.10.0)** |
| **web** | webmail-subdomain (`mail.<domeniu>/mail/` + branding HTTP_HOST), patch-uri idempotente | provisioning (patch) | **implementat (v0.6.0)** |
| **spam** | rspamd: fișiere noi fork-tracked (installer 446l `setup/rspamd.sh` + UI `system-spam.html`) + 4 patch-uri integrare (mail-postfix/spamassassin/daemon-api/index, signature-gate, dry-run+revert) | provisioning + runtime | **implementat (v0.8.0)** |

Runtime vs provisioning:
- **runtime** = cod Python care se cuplează în daemon-ul de management la rulare (hook marcat).
- **provisioning** = pași de setup / fișiere de config aplicate **după** `setup/start.sh` upstream,
  idempotent, de către `apply_setup_overlay.sh`.

---

## Monitorul DMARC

Rapoartele cu surse IP neconfirmate și aliniere reușită apar în sumarul
informativ. Alertele imediate disting eșecurile raportate de aliniere și
măsurile de aplicare a politicii de constatările care cer validare.
Șabloanele afișează intervalul raportorului și identificatorul de raportare.
Rezervarea notificărilor și identificatorii tehnici se calculează din aceleași
date ca înaintea schimbării textului.

## Zona `status` — comportament

Pagina admin `#system_status` apelează `/system/status` (daemon.py), care rulează
`run_checks()` upstream și colectează rezultate într-o listă structurată. Overlay-ul
**post-procesează** acea listă.

Principiu cheie: **NU mascăm orbește**. Re-verificăm fiecare eroare față de realitatea
**publică** (DNS 1.1.1.1/8.8.8.8, HTTP, TLS) și o trecem pe verde DOAR dacă chiar e în regulă
în lumea reală. Erorile pe care nu le recunoaștem rămân vizibile (nu ascundem probleme noi).

Cauze rădăcină ale false-pozitivelor pe acest box:
1. **DNS extern** — domeniile sunt pe Cloudflare; MiaB se așteaptă să fie EL nameserverul.
2. **NAT + resolver split-horizon** — box cu IP public și IP privat distincte; resolverul
   intern (de ex. un DNS de domeniu) întoarce IP-uri interne. Publicul e corect.

| Check upstream | Re-verificare overlay | Rezultat |
|---|---|---|
| Stare upstream MiaB | GitHub Compare API între hash-ul local `HEAD` și `mail-in-a-box/mailinabox:main`; numărăm și titlurile cu `security`/`CVE`/`vulnerability`, apoi comparăm SHA-urile cu `upstream_commit_reviews` | ✓ când toate commiturile au verdict documentat (inclusiv divergență intenționată de fork); ⚠ pentru commituri neevaluate sau verificare indisponibilă; ✖ numai când rămâne securitate neevaluată |
| NS / glue records „incorecte" | dacă NS public ≠ box ⇒ DNS extern intenționat | ✓ „DNS gestionat extern" |
| „trebuie să rezolve la IP-ul box" (subdomenii servite) | A public == IP public box? | ✓ dacă da, altfel rămâne ✖ |
| „ar trebui să rezolve la box" (site găzduit altundeva) | înlocuit cu **site-live** (HTTP/HTTPS GET) | ✓ dacă site răspunde |
| MX „lipsă" | MX public == `$PRIMARY_HOSTNAME`? | ✓ dacă da, altfel ✖ |
| DNSSEC DS lipsă/greșit | lanț DNSSEC valid în DNS public? | ✓ dacă valid, altfel ✖ |
| MTA-STS lipsă | policy reală (TXT `_mta-sts` + `https://mta-sts.<d>/.well-known/mta-sts.txt`) | ✓ dacă există, ✖ acționabil dacă nu |

Check-uri **noi** adăugate per domeniu: site-live, MX-afirmativ + SMTP 25 reachable,
cert expiry pe subdomeniile servite (`mail.`/`autoconfig.`/`autodiscover.`), DNSSEC validat public.

---

## Workflow upgrade upstream

> ⚠ **FORK SUVERAN (2026-06-09):** NU mai facem `git merge upstream/main`. Upstream = sursa de **cherry-pick selectiv**. Vezi `CLAUDE.md` → "DECIZIE DE BAZĂ". Pasul 1 de mai jos = doar cand cherry-pick-uiesti un commit upstream anume.

```bash
# 1. Cherry-pick selectiv din upstream (NU merge complet)
git fetch upstream && git cherry-pick <commit>     # doar fix-uri/features evaluate manual

# 2. Reaplicare overlay (idempotent, citeste .geseidl-edition)
python3 management/geseidl_edition/apply_overlay.py apply
sudo bash setup/geseidl_edition/apply_setup_overlay.sh   # cand zonele provisioning sunt migrate

# 3. Restart daemon management
sudo systemctl restart mailinabox
```

`apply_overlay.py`:
- `status`  — arată ce hook-uri sunt aplicate / lipsesc
- `apply`   — inserează blocurile marcate lipsă (idempotent)
- `remove`  — scoate blocurile marcate (revine la upstream curat)
- `selftest`— rulează engine-ul pe un eșantion de rezultate, fără server

---

## Reguli

- Hook în fișier upstream = **doar** bloc marcat `# >>> GESEIDL EDITION OVERLAY >>>` / `# <<< ... <<<`,
  cât mai mic, cu `try/except` (o eroare în overlay nu trebuie să spargă pagina de status).
- Logica reală trăiește **exclusiv** în `geseidl_edition/` — niciodată în corpul funcțiilor upstream.
- Orice check nou re-verifică realitatea; nu presupune, nu maschează.
- O zonă nouă = un fișier în `zones/` (runtime) și/sau un folder în `setup/.../zones/` (provisioning),
  înregistrat în manifest.

---

## Vezi și

- [Audit IMAP pentru folderele de trimise, versiunea 0.22.0](../../setup/geseidl_edition/zones/mail/SENT-AUDIT.md) cu filtrare după rolurile declarate, rotație zilnică și retenție de 30 zile.

- [Antispam și reputație DNS, versiunea 0.20.0](../../setup/geseidl_edition/zones/spam/ANTISPAM.md): profil privat, plan/apply, teste native și recuperare.

- Fork: `robertpopa22/mailinabox`
