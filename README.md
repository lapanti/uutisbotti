# uutisbotti

Lukee RSS-syötteitä sekä Facebook-sivun ja Instagram-tilin postauksia ja postaa uudet kohteet
Discord-kanavalle webhookin kautta. GitHub Actions ajaa
botin kerran tunnissa. Syötteet, kategoriasuodatus ja webhookin nimi tulevat konfiguraatiosta;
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
takaisin repoon (`chore(state): posted items <päivä>`).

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
| `sources[].page_id` | Facebook-sivun numeerinen tunniste (`facebook`) |
| `sources[].ig_user_id` | Instagram-tilin tunniste (`instagram`) |
| `sources[].token_env` | ympäristömuuttuja, jossa token on (`facebook`, `instagram`), esim. `"META_PAGE_TOKEN"` |
| `sources[].api_version`, `sources[].limit` | Graph API -versio (oletus `v27.0`) ja luettujen postausten määrä (oletus 25) |

Postausten kuva on `assets/avatar.png` (Vihreät Kirkkonummi -logo valkoisena Vihreiden
tummanvihreällä `#006845`), ja `avatar_url` osoittaa sen raw.githubusercontent.com-osoitteeseen.

Blogin tai aloitteiden lisääminen: `"categories": ["Tiedotteet", "Blogi", "Aloitteet"]`.

## Facebook ja Instagram

Botti lukee sivun omat postaukset (`GET /{page-id}/posts`) ja Instagram-tilin julkaisut
(`GET /{ig-user-id}/media`) Meta Graph API:sta yhdellä sivun tokenilla. Otsikoksi tulee tekstin
ensimmäinen rivi ja otteeksi loput. Kuva on postauksen oma kuva (videosta pikkukuva), ja botti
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
   esim. `/tmp/meta-state.json`: `{"kirkkonummenvihreat-fb": [], "kirkkonummenvihreat-ig": []}`.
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

- `feed.yml`: kerran tunnissa (ja käsin *Run workflow*). Secretit: `DISCORD_WEBHOOK_URL` ja
  Facebook/Instagram-lähteille `META_PAGE_TOKEN`.
  Committaa `state.json`in vain, jos se muuttui.
- `keepalive.yml`: GitHub poistaa ajastetut workflowt käytöstä julkisessa repossa 60 päivän
  hiljaisuuden jälkeen. Keepalive ottaa `feed`in uudelleen käyttöön kerran kuussa committaamatta.

Webhook: Discord-kanavan asetukset → Integraatiot → Webhookit → Uusi webhook → Kopioi webhookin URL.
Lisää se repoon: Settings → Secrets and variables → Actions → New repository secret
`DISCORD_WEBHOOK_URL`. Kanava valitaan webhookia luodessa; nimi ja kuva voidaan antaa Discordissa
tai konfiguraatiossa.

## Testit

```sh
python -m unittest discover -s tests
```

Ei riippuvuuksia: vain Pythonin standardikirjasto (3.12+).

## Lisenssi

AGPL-3.0-or-later, ks. `LICENSE`.
