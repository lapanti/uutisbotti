# uutisbotti

Lukee RSS-syötteitä sekä Facebook-sivun ja Instagram-tilin postauksia ja postaa uudet kohteet
Discord-kanavalle webhookin kautta. GitHub Actions ajaa
botin kolmesti päivässä. Syötteet, kategoriasuodatus ja webhookin nimi tulevat konfiguraatiosta;
koodissa ei ole mitään yhden yhdistyksen omaa.

- Postaus: otsikko linkkinä kirjoitukseen, lyhyt ote kuvauksesta (HTML poistettu, enintään 300
  merkkiä), julkaisupäivä ja kategoria alatunnisteessa. Botti ei koskaan tägää ketään.
- Kuva: RSS-syötteessä ei yleensä ole kuvia, joten botti hakee postattavan kirjoituksen sivulta
  jakokuvan (`og:image`) ja näyttää sen isona. Botti lataa kuvan itse ja lähettää sen viestin
  liitteenä (JPEG/PNG/GIF/WEBP, enintään 8 Mt), koska Discord ei aina pääse hakemaan kuvaa
  sivustolta. Jos lataus ei onnistu, postaus lähtee ilman kuvaa. Pois päältä lähdekohtaisesti:
  `"page_image": false`. Tarkistus: `python -m uutisbotti --page-image <kirjoituksen osoite>`
  (myös käsiajon `page_image`-kentässä GitHubissa).
- Kategoriasuodatus: vain kohteet, joilla on jokin `categories`-listan kategorioista, postataan.
  Alatunnisteeseen tulee se konfiguroitu kategoria, joka osui. WordPress julkaisee myös tagit
  `<category>`-kenttinä, joten tagit eivät päädy alatunnisteeseen.
- Postaukset menevät vanhimmasta uusimpaan, enintään `max_posts_per_run` kerralla (oletus 5).
  Loput jäävät seuraavaan ajoon.

## Ota käyttöön omalle yhdistyksellesi

Botti sopii mille tahansa paikallisyhdistykselle, piirille tai kuntajärjestölle, jolla on
RSS-syöte (WordPressissä `https://<sivusto>/feed/`). Tarvitset GitHub-tilin ja Discord-palvelimen,
jolla voit hallita webhookeja. Ohjelmointia ei tarvita, ja GitHub Actions on julkisessa repossa
ilmainen.

Koodissa ei ole mitään Kirkkonummen omaa. Yhdistyskohtaista on vain kolmessa paikassa, jotka
korvaat omillasi:

| Tiedosto | Mitä teet |
|---|---|
| `config.json` | oma syöte, kategoriat, nimi, kuvan osoite ja väri (vaihe 2) |
| `state.json` | tyhjennetään, jotta botti aloittaa alusta (vaihe 3) |
| `assets/avatar.png` | oma logo (vaihe 2); tämä on Kirkkonummen Vihreiden tunnus |

### 1. Forkkaa repo

1. Avaa <https://github.com/lapanti/uutisbotti> ja paina **Fork**. Pidä repo julkisena: silloin
   Actions on ilmainen ja logo näkyy Discordissa suoraan reposta.
2. Avaa forkin **Actions**-välilehti ja paina **I understand my workflows, go ahead and enable
   them**. GitHub ei aja forkin workfloweja ennen tätä, eikä `feed` muuten käynnisty koskaan.

Muokkaukset voi tehdä GitHubin selaimessa (tiedoston kynäkuvake → *Commit changes*) tai omalla
koneella.

### 2. Muokkaa `config.json`

```json
{
  "webhook": {
    "username": "Esimerkkilän Vihreät",
    "avatar_url": "https://raw.githubusercontent.com/<käyttäjä>/uutisbotti/main/assets/avatar.png",
    "color": "#006845"
  },
  "max_posts_per_run": 5,
  "max_age_days": 14,
  "sources": [
    {
      "id": "esimerkkilanvihreat",
      "type": "rss",
      "url": "https://esimerkkilanvihreat.fi/feed/",
      "categories": ["Tiedotteet", "Blogi"]
    }
  ]
}
```

- `username`: nimi, joka näkyy postausten lähettäjänä.
- `avatar_url`: vaihda `<käyttäjä>` omaksi GitHub-käyttäjäksesi tai organisaatioksesi ja korvaa
  `assets/avatar.png` omalla logollasi (neliö, esim. 512 × 512 PNG). Jos jätät osoitteen
  ennalleen, postauksissa näkyy Kirkkonummen logo. Voit myös poistaa rivin ja asettaa kuvan
  Discordin webhook-asetuksissa.
- `color`: embedin reunan väri. Vihreiden tummanvihreä on `#006845`.
- `sources[].id`: **vaihda omaksesi** (lyhyt, pysyvä, esim. sivuston nimi ilman pisteitä). Botti
  tunnistaa uuden lähteen tästä ja merkitsee sen vanhat kirjoitukset nähdyiksi postaamatta niitä.
- `sources[].url`: oma syötteesi. Tarkista, että osoite avautuu selaimessa XML:nä.
- `sources[].categories`: sivustosi kategorioiden nimet täsmälleen kuten WordPressissä (isot ja
  pienet kirjaimet saavat erota). Jätä pois, jos haluat postata kaiken.

Kaikki avaimet: ks. [Konfiguraatio](#konfiguraatio). Useampi syöte (esim. piiri ja yhdistys
samalle kanavalle) on useampi rivi `sources`-listassa, kullakin oma `id`.

### 3. Tyhjennä `state.json`

Korvaa koko tiedoston sisältö tällä:

```json
{"sources": {}}
```

Muuten tiedostossa ovat Kirkkonummen kirjoitusten tunnisteet. Ensimmäinen ajo **seedaa**: se
merkitsee syötteen nykyiset kirjoitukset nähdyiksi eikä postaa mitään. Vasta sen jälkeen
julkaistut kirjoitukset postataan. Jos haluat seedata käsin etukäteen:
`python -m uutisbotti --seed` ja committaa `state.json`.

### 4. Luo Discord-webhook ja secret

1. Discordissa: kanavan asetukset (hammasratas) → **Integraatiot** → **Webhookit** → **Uusi
   webhook** → valitse kanava → **Kopioi webhookin URL**.
2. GitHubissa forkin **Settings** → **Secrets and variables** → **Actions** → **New repository
   secret**. Nimi `DISCORD_WEBHOOK_URL`, arvoksi kopioitu osoite.

Webhookin osoite on salasana: kuka tahansa, jolla se on, voi postata kanavalle. Älä laita sitä
mihinkään tiedostoon, viestiin tai issueen. Jos se vuotaa, poista webhook Discordissa ja tee uusi.
Botti ei koskaan tulosta osoitetta lokiin, ja GitHub peittää secretit lokista.

### 5. Kokeile

1. **Kuivaharjoitus**: Actions → **feed** → **Run workflow** → rasti kohtaan *Only print what
   would be posted* → **Run workflow**. Avaa ajo ja `python -m uutisbotti` -vaihe. Tyhjällä
   `state.json`illa lokissa on `[<id>] seeded N items, posted nothing`. Jos siinä on
   `fetch failed` tai `fetch blocked`, syötteen osoite on luultavasti väärin.
2. **Oikea ajo**: sama ilman rastia. Se seedaa ja committaa `state.json`in
   (`chore(state): update <päivä>`). Discordiin ei tule vielä mitään: niin kuuluu.
3. **Testipostaus**: poista `state.json`ista yksi kategorioihin osuvan, alle `max_age_days`
   päivää vanhan kirjoituksen tunniste (rivi listasta, huomaa pilkut) ja aja workflow uudelleen.
   Kirjoitus tulee kanavalle, ja tunniste palaa tiedostoon.

Sen jälkeen botti ajaa itsensä kolmesti päivässä (klo 7.17, 12.17 ja 17.17 talviaikaa; cron on
UTC:nä, joten kesällä tuntia myöhemmin). Tiheämpi ajastus: muuta `cron`-riviä `feed.yml`issä. GitHub voi viivästää ajastettuja
ajoja ruuhka-aikoina. Jos ajastettuja ajoja ei tule lainkaan, ks.
[Ulkoinen ajastin](#ulkoinen-ajastin-cloudflare).

Omalla koneella (Python 3.12 tai uudempi, ei asennettavaa):

```sh
python -m uutisbotti --dry-run
```

Facebook- ja Instagram-lähteet: ks. [Uusi lähdetyyppi](#uusi-lähdetyyppi).

### Päivitykset

Alkuperäinen repo committaa `state.json`in usein, joten GitHubin **Sync fork** törmää aina siihen.
**Älä paina *Discard commits***: se palauttaa forkin alkuperäiseksi `config.json`ia myöten, ja
botti alkaa postata Kirkkonummen syötettä sinun kanavallesi. Tuo koodimuutokset käsin tai
yhdistä ne niin, että omat `config.json`, `state.json` ja `assets/` säilyvät:

```sh
git fetch https://github.com/lapanti/uutisbotti.git main
git merge FETCH_HEAD    # ristiriidoissa: git checkout --ours config.json state.json assets/
```

### Vianetsintä

Ajojen lokit: Actions → **feed** → ajo → `python -m uutisbotti`. Jokainen rivi alkaa lähteen
`id`:llä.

- **Postaus ilman kuvaa.** Lokissa on `image: …` (sivulta löytynyt jakokuva) tai `image: none on
  page`. Tarkista yksittäinen sivu: Run workflow → *Debug: only print the og:image found on this
  page URL* → kirjoituksen osoite, tai omalla koneella
  `python -m uutisbotti --page-image <kirjoituksen osoite>`. Jos kuvaa ei löydy, lisää
  WordPressiin artikkelikuva (featured image) tai SEO-lisäosa, joka tuottaa `og:image`-tagin.
- **`image in Discord: 0x0`.** Discord ei näyttänyt kuvaa. Botti lähettää kuvan liitteenä, koska
  Discord ei aina pääse hakemaan sitä sivustolta (osa palveluntarjoajista estää Discordin
  palvelimet). Katso tämän rivin yläpuolelta `image download failed (…)` tai `image not uploadable
  (type or size)`: kuvan pitää olla JPEG, PNG, GIF tai WEBP ja enintään 8 Mt. Jos sivusto estää
  myös botin (`HTTP 403`), postaus lähtee ilman kuvaa; `"page_image": false` lähteessä lopettaa
  yritykset.
- **`post failed: HTTP 404` tai `HTTP 401`.** Webhook on poistettu tai secret on väärin. Tee uusi
  webhook ja päivitä secret. Postaus yritetään uudelleen seuraavalla ajolla.
- **`post failed: HTTP 400`.** Discord hylkäsi viestin. Botti yrittää samaa kirjoitusta joka ajo
  ennen uudempia. Ohita se: etsi lokirivin otsikolla kirjoitus syötteestä (selaimessa), lisää sen
  `<guid>` (tai `<link>`, jos guidia ei ole) lähteen `seen`-listaan `state.json`issa ja tee issue.
- **`fetch failed: …`.** Syöte ei vastannut tai ei ole RSS 2.0:aa. Muut lähteet ajetaan silti.
- **`fetch blocked since …: HTML page instead of a feed`.** Sivusto lähetti syötteen tilalla
  HTML-sivun, luultavasti palveluntarjoajan bottisuojauksen välisivun. Se osuu satunnaisesti
  GitHubin osoitteisiin ja on tähän asti mennyt ohi seuraaviin ajoihin mennessä. Kirjoituksia ei
  katoa: ne postataan, kun syöte taas vastaa. Ajo epäonnistuu vasta, kun esto on kestänyt
  vuorokauden. Uusi lähde ja `--seed` epäonnistuvat heti, koska osoite voi olla väärä. Pysyvä korjaus: pyydä sivuston ylläpitoa tai webhotellia päästämään `/feed/` läpi
  bottisuojauksesta.
- **`DISCORD_WEBHOOK_URL is not set`.** Secret puuttuu tai sen nimi on väärin (vaihe 4).
- **State-commit epäonnistuu (`403`).** Settings → Actions → General → *Workflow permissions* →
  *Read and write permissions*.
- **Ote loppuu kummalliseen lauseeseen.** WordPress-lisäosat lisäävät kuvauksen loppuun omia
  alatunnisteitaan. Oletus poistaa englanninkielisen *The post … first appeared on …*. Muut:
  `drop_paragraphs`, esim. `["(first appeared on|appeared first on)", "ilmestyi ensin"]`.
- **Ajastus pysähtyi.** GitHub poistaa ajastetut workflowt julkisesta reposta, jos repossa ei ole
  ollut toimintaa 60 päivään. `keepalive` ottaa `feed`in uudelleen käyttöön kerran kuussa, mutta
  se on itsekin ajastettu, eikä ole varmaa, ettei sitä poisteta samalla. Jos *Actions*-sivulla
  lukee *This scheduled workflow is disabled*, paina **Enable workflow** (`feed` ja `keepalive`).
  Oma commit nollaa laskurin; botin omat `state.json`-commitit luultavasti eivät.
- **Kanavalle tuli vanhoja kirjoituksia.** `id` oli jo `state.json`issa toisella syötteellä tai
  sivusto vaihtoi kirjoitusten tunnisteet. `max_age_days` rajaa tulvan, ja `max_posts_per_run`
  rajaa sen viiteen kerralla. Korjaus: `python -m uutisbotti --seed` ja committaa `state.json`.

## Rakenne

| Moduuli | Tehtävä |
|---|---|
| `uutisbotti/sources/` | lähdetyypit: `rss.py` lukee RSS 2.0 -syötteen (esim. WordPressin `/feed/`), `facebook.py` ja `instagram.py` Meta Graph API:a (`meta.py`) |
| `uutisbotti/run.py` | suodatus, tuplien esto ja postausjärjestys |
| `uutisbotti/state.py` | `state.json`: mitkä kohteet on jo käsitelty |
| `uutisbotti/discord.py` | webhook-viesti (embed) |

### Tuplien esto

Webhook ei näe kanavan historiaa, joten botin ainoa muisti on `state.json`. Siihen tallennetaan
jokaisen lähteen kaikki nähdyt kohteet, myös suodatuksessa pois jääneet. CI committaa tiedoston
takaisin repoon (`chore(state): update <päivä>`). Jos syötteen tilalla tulee HTML-sivu,
`blocked_since` kertoo, mistä alkaen; onnistunut haku poistaa sen.

- **Uusi lähde** (ei vielä `state.json`issa) merkitään ensimmäisellä ajolla nähdyksi postaamatta
  mitään. Syötteen vanhat kirjoitukset eivät siis tulvi kanavalle.
- **Uusi kategoria** suodattimessa ei postaa vanhoja kirjoituksia, koska ne on jo merkitty nähdyiksi.
  Vain sen jälkeen julkaistut postataan.
- **Yli `max_age_days` päivää** (oletus 14) vanhat uudet kohteet ohitetaan. Tämä suojaa, jos sivusto
  vaihtaa kohteiden tunnisteita ja koko syöte näyttää yhtäkkiä uudelta.
- **`skip_links_to`** (lista verkkotunnuksia): kohde, joka jakaa linkin johonkin näistä tunnuksista
  tai sen alitunnukseen, ohitetaan ja merkitään nähdyksi. Facebook-postaus, joka jakaa
  kirkkonummenvihreat.fi-artikkelin, on jo tullut kanavalle RSS:n kautta.
- Instagramiin ja Facebookiin jaettu sama postaus tulee kanavalle kahdesti, kerran kummastakin
  lähteestä. Lähteiden välillä ei verrata tekstejä.
- Epäonnistunut postaus yritetään uudelleen seuraavalla ajolla. Tila tallennetaan jokaisen
  onnistuneen postauksen jälkeen.

### Uusi lähdetyyppi

Uusi lähdetyyppi on moduuli `uutisbotti/sources/<tyyppi>.py`, jossa on
`fetch(options) -> list[Item]`, ja rivi `FETCHERS`-sanakirjaan tiedostossa `sources/__init__.py`.
Suodatus, tuplien esto ja postaus toimivat sellaisinaan. Salaisuudet tulevat ympäristömuuttujasta ja
GitHub-secretistä, ei konfiguraatiosta.

## Konfiguraatio

`config.json` on repossa, koska siinä ei ole salaisuuksia. Pohja: `config.example.json`.

| Avain | Merkitys |
|---|---|
| `webhook.username`, `webhook.avatar_url` | postausten lähettäjän nimi ja kuva (valinnaisia) |
| `webhook.color` | embedin reunan väri, esim. `"#2e7d32"` (valinnainen) |
| `max_posts_per_run`, `max_age_days` | ks. yllä |
| `sources[].id` | lyhyt pysyvä tunniste; `state.json`in avain. Älä vaihda, tai lähde seedataan uudelleen |
| `sources[].type` | `rss`, `facebook` tai `instagram` |
| `sources[].name` | näytetään otsikon yläpuolella (valinnainen) |
| `sources[].url` | syötteen osoite (`rss`) |
| `sources[].categories` | postattavat kategoriat; tyhjä tai puuttuva = kaikki |
| `sources[].excerpt_length` | otteen enimmäispituus, oletus 300 |
| `sources[].skip_links_to` | ohita kohteet, jotka jakavat linkin näihin verkkotunnuksiin (ks. yllä) |
| `sources[].page_image` | hae jakokuva kirjoituksen sivulta; oletus `true` RSS:lle, `false` muille |
| `sources[].drop_paragraphs` | säännölliset lausekkeet; kuvauksen kappaleet, joihin jokin osuu, jätetään otteesta pois. Oletus poistaa WordPressin *The post … first appeared on …* -alatunnisteen. Oma lista korvaa oletuksen |
| `sources[].page_id` | Facebook-sivun numeerinen tunniste (`facebook`) |
| `sources[].ig_user_id` | Instagram-tilin tunniste (`instagram`) |
| `sources[].token_env` | ympäristömuuttuja, jossa token on (`facebook`, `instagram`), esim. `"META_PAGE_TOKEN"` |
| `sources[].api_version`, `sources[].limit` | Graph API -versio (oletus `v27.0`) ja luettujen postausten määrä (oletus 25) |

Tässä repossa postausten kuva on `assets/avatar.png` (Vihreät Kirkkonummi -logo valkoisena
Vihreiden tummanvihreällä `#006845`), ja `avatar_url` osoittaa sen raw.githubusercontent.com-osoitteeseen.
Forkissa vaihda molemmat, ks. [Ota käyttöön](#2-muokkaa-configjson).

Blogin tai aloitteiden lisääminen: `"categories": ["Tiedotteet", "Blogi", "Aloitteet"]`.

## Facebook ja Instagram

Botti lukee sivun omat postaukset (`GET /{page-id}/posts`) ja Instagram-tilin julkaisut
(`GET /{ig-user-id}/media`) Meta Graph API:sta yhdellä sivun tokenilla. Otsikoksi tulee tekstin
ensimmäinen virke (alle 30 merkin avaus saa seuraavan virkkeen mukaan) ja otteeksi loput. Kuva on postauksen oma kuva (videosta pikkukuva), ja botti
lataa sen liitteeksi kuten RSS-kuvat. Alatunnisteeseen tulee "Facebook" tai "Instagram".

Token on salaisuus: se kulkee Graph API -pyynnön osoitteessa, joten botti ei koskaan tulosta
osoitetta, ja virheilmoituksissa on vain Graph API:n virhekoodi ja -viesti. Älä laita tokenia
`config.json`iin, komentoriville tai chattiin.

### Meta-asetukset (tehdään kerran)

1. **Instagram-tili** on oltava ammattilaistili (yritys tai sisällöntuottaja) ja linkitetty
   Facebook-sivuun: Instagram → Asetukset → Tilikeskus, tai sivun asetukset → Linkitetyt tilit.
2. **Meta-sovellus**: [developers.facebook.com/apps/creation](https://developers.facebook.com/apps/creation/)
   → nimi ja sähköposti → käyttötapaukseksi (*use case*) *Manage everything on your Page* (lisää
   valinnainen `pages_read_engagement`) → yritysportfolio → valmis. Lisää sovellukseen tuote
   *Facebook Login* Instagram-oikeutta varten. Käyttötapauksia ei voi poistaa jälkikäteen. Jos
   Explorer ei tarjoa vaiheen 3 oikeuksia, lisää ne sovelluksen käyttötapauksen asetuksista.
   Pidä sovellus kehitystilassa (*Development*); olet sen ylläpitäjä (admin).
   App Reviewta ei tarvita: kehitystilassa *Standard Access* -oikeudet riittävät käyttäjille, joilla
   on rooli sovelluksessa, ja botti lukee vain omaa sivuasi.
3. **Lyhytikäinen käyttäjätoken**: [Graph API Explorer](https://developers.facebook.com/tools/explorer/)
   → valitse sovellus → *User Token* → lisää oikeudet `pages_show_list`, `pages_read_engagement`,
   `pages_read_user_content` ja `instagram_basic` → *Generate Access Token* → hyväksy sivu ja
   Instagram-tili.
4. **Pitkäikäinen käyttäjätoken** (n. 60 päivää): vaihda edellinen Explorerissa tai terminaalissa.
   App ID ja App Secret löytyvät sovelluksen *App settings → Basic* -sivulta; myös App Secret on
   salaisuus.
   ```
   GET /v27.0/oauth/access_token?grant_type=fb_exchange_token&client_id={app-id}&client_secret={app-secret}&fb_exchange_token={lyhytikäinen token}
   ```
5. **Sivun token**: `GET /v27.0/me/accounts` pitkäikäisellä käyttäjätokenilla. Vastauksessa on sivun
   `id` (→ `page_id`) ja `access_token`. Pitkäikäisestä käyttäjätokenista saadulla sivun tokenilla
   ei ole vanhenemisaikaa. Tarkista [Access Token Debuggerilla](https://developers.facebook.com/tools/debug/accesstoken/):
   *Expires: Never*. Token lakkaa toimimasta, jos vaihdat Facebook-salasanasi, poistat sovelluksen
   tai menetät roolisi sivulla. Silloin toista vaiheet 3–5.
6. **Instagram-tilin tunniste**: `GET /v27.0/{page-id}?fields=instagram_business_account` sivun
   tokenilla. Vastauksen `instagram_business_account.id` on `ig_user_id`.
7. **GitHub-secret**: Settings → Secrets and variables → Actions → New repository secret
   `META_PAGE_TOKEN`, arvoksi sivun token. Sama token käy molempiin lähteisiin.
8. **Paikallisesti** pidä token repon ulkopuolella, esim. `~/.config/uutisbotti/meta-token`.
   Uusi lähde vain seedataan, joten kokeile erillisellä konfiguraatiolla, jossa on pelkät uudet
   lähteet (vaihe 9), ja tilatiedostolla, jossa lähteet ovat jo tuttuja mutta mitään ei ole nähty,
   esim. `/tmp/meta-state.json`: `{"sources": {"kirkkonummenvihreat-fb": {"seen": []}, "kirkkonummenvihreat-ig": {"seen": []}}}`.
   Kuivaharjoitus tulostaa silloin viestit, jotka postattaisiin:
   ```sh
   META_PAGE_TOKEN="$(cat ~/.config/uutisbotti/meta-token)" python -m uutisbotti --dry-run --config /tmp/meta-config.json --state /tmp/meta-state.json
   ```
9. **Konfiguraatio**: lisää lähteet `config.json`iin vasta, kun token on asetettu. Muuten jokainen
   ajo epäonnistuu. Ensimmäinen ajo seedaa uudet lähteet postaamatta.
   ```json
   {
     "id": "kirkkonummenvihreat-fb",
     "type": "facebook",
     "page_id": "<sivun id>",
     "token_env": "META_PAGE_TOKEN",
     "skip_links_to": ["kirkkonummenvihreat.fi"]
   },
   {
     "id": "kirkkonummenvihreat-ig",
     "type": "instagram",
     "ig_user_id": "<instagram-tilin id>",
     "token_env": "META_PAGE_TOKEN"
   }
   ```

Graph API -versio vanhenee noin kahden vuoden kuluttua julkaisusta (v27.0: marraskuu 2026). Uuden
version saa käyttöön `api_version`-avaimella tai muuttamalla oletusta tiedostossa `sources/meta.py`.

## Paikallinen testi

Webhookin osoite on salaisuus: pidä se repon ulkopuolella.

```sh
python -m uutisbotti --dry-run          # tulosta, mitä postattaisiin; ei postaa eikä muuta tilaa
python -m uutisbotti --seed             # merkitse kaikki nykyiset kohteet nähdyiksi postaamatta
DISCORD_WEBHOOK_URL="$(cat ~/.config/uutisbotti/webhook)" python -m uutisbotti   # oikea ajo
META_PAGE_TOKEN="$(cat ~/.config/uutisbotti/meta-token)" python -m uutisbotti --dry-run   # FB/IG
```

`--dry-run` ei tarvitse webhookia. Se näyttää myös ohitetut kohteet ja syyn (kategoria, ikä).
Kuivaharjoitus tuoreella `state.json`illa näyttää vain seedauksen; kokeile poistamalla
`state.json`ista yksi tunniste.

## GitHub Actions

- `feed.yml`: kolmesti päivässä (ja käsin *Run workflow*). Secretit: `DISCORD_WEBHOOK_URL` ja
  Facebook/Instagram-lähteille `META_PAGE_TOKEN`, valinnaisesti `HEALTHCHECK_URL` (ks. Valvonta).
  Committaa `state.json`in vain, jos se muuttui.
- `keepalive.yml`: GitHub poistaa ajastetut workflowt käytöstä julkisessa repossa 60 päivän
  hiljaisuuden jälkeen. Keepalive ottaa `feed`in uudelleen käyttöön kerran kuussa committaamatta.
- `test.yml`: lint (ruff) ja testit Python 3.12:lla ja uusimmalla vakaalla versiolla jokaiseen
  pull requestiin ja `main`-haaran pushiin. Ei käytä secretejä eikä verkkoa.

### Ulkoinen ajastin (Cloudflare)

Tämän repon `feed`-ajastukseen ei voi luottaa: aluksi se ei käynnistynyt kertaakaan, vaikka
workflow oli käytössä ja käsin käynnistetyt ajot toimivat. Siksi `feed`in käynnistää yhteinen
Cloudflare Worker `botti-ajastin` (oma repo), joka hoitaa myös kokousbotin. Se käynnistää `feed`in
GitHubin API:lla kolmesti päivässä (klo 7.47, 12.47 ja 17.47 talviaikaa), samoin kuin *Run
workflow*.

GitHubin oma ajastus käynnistää ajon silti silloin tällöin: 4.12.2026 alkaen noin kerran päivässä,
20 minuutista 10 tuntiin myöhässä. Ne näkyvät Actions-sivulla tapahtumalla `schedule`. Ylimääräinen
ajo ei haittaa: `concurrency` laittaa sen jonoon, ja `state.json` estää tuplat.

Workerin token on fine-grained token, jolla on *Actions: Read and write* tähän repoon ja
kokousbottiin. Ajot näkyvät Actions-sivulla tapahtumalla `workflow_dispatch`, Workerin virheet
Cloudflaren *Observability*-lokissa (Workers → `botti-ajastin`). Token vanhenee asetetun ajan
jälkeen: uusi se Workerin salaisuudeksi `GITHUB_TOKEN`.

### Valvonta

GitHub ilmoittaa epäonnistuneesta ajosta, mutta ei ajosta, joka jäi kokonaan käynnistymättä (esim.
Workerin token vanheni). Siksi `feed` lähettää lopuksi pingin `HEALTHCHECK_URL`-osoitteeseen:
onnistuneesta ajosta osoitteeseen sellaisenaan, epäonnistuneesta perään `/fail`. Esimerkiksi
[healthchecks.io](https://healthchecks.io):ssa luo tarkistus, jonka aikataulu on cron
`47 5,10,15 * * *` (UTC, Workerin ajat) ja armonaika 1 tunti, ja kopioi sen ping-osoite secretiksi.
Palvelu hälyttää sekä `/fail`-pingistä että pingin puuttumisesta. Alle vuorokauden
kestänyt syötteen esto (`fetch blocked`) lasketaan onnistuneeksi ajoksi. Ilman secretiä,
`dry_run`-ajossa ja `page_image`-ajossa askel ohitetaan.

Webhook: Discord-kanavan asetukset → Integraatiot → Webhookit → Uusi webhook → Kopioi webhookin URL.
Lisää se repoon: Settings → Secrets and variables → Actions → New repository secret
`DISCORD_WEBHOOK_URL`. Kanava valitaan webhookia luodessa; nimi ja kuva voidaan antaa Discordissa
tai konfiguraatiossa.

## Testit

```sh
python -m unittest discover -s tests
```

Botilla ei ole riippuvuuksia: vain Pythonin standardikirjasto (3.12+). Testit eivät käytä verkkoa.
Kehitystyökalut (vain kehittäjälle, asetukset `pyproject.toml`issa), esim. [uv](https://docs.astral.sh/uv/):

```sh
uvx ruff check .                                                        # lint
uvx --with coverage coverage run -m unittest discover -s tests && uvx coverage report   # kattavuus
```

CI vaatii vähintään 90 % haarakattavuuden.

## Lisenssi

Koodi: AGPL-3.0-or-later, ks. `LICENSE`. Saat käyttää, muuttaa ja jakaa sitä vapaasti. Jos
jaat muutetun version tai tarjoat sitä palveluna muille, julkaise muutoksesi samalla lisenssillä.
Julkinen fork täyttää tämän.

`assets/avatar.png` on Kirkkonummen Vihreiden tunnus, ei osa koodia: korvaa se forkissa omallasi.
