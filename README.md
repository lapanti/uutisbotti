# uutisbotti

Lukee RSS-syötteitä ja postaa uudet kohteet Discord-kanavalle webhookin kautta. GitHub Actions ajaa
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
| `uutisbotti/sources/` | lähdetyypit; `rss.py` lukee RSS 2.0 -syötteen (esim. WordPressin `/feed/`) |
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
- Epäonnistunut postaus yritetään uudelleen seuraavalla ajolla. Tila tallennetaan jokaisen
  onnistuneen postauksen jälkeen.

### Uusi lähdetyyppi

Facebook- ja Instagram-postaukset (Meta Graph API, sivun token) voi lisätä myöhemmin uutena
lähdetyyppinä: moduuli `uutisbotti/sources/<tyyppi>.py`, jossa on `fetch(options) -> list[Item]`, ja
rivi `FETCHERS`-sanakirjaan tiedostossa `sources/__init__.py`. Suodatus, tuplien esto ja postaus
toimivat sellaisinaan. Token tulee ympäristömuuttujasta ja GitHub-secretistä, ei konfiguraatiosta.

## Konfiguraatio

`config.json` on repossa, koska siinä ei ole salaisuuksia. Pohja: `config.example.json`.

| Avain | Merkitys |
|---|---|
| `webhook.username`, `webhook.avatar_url` | postausten lähettäjän nimi ja kuva (valinnaisia) |
| `webhook.color` | embedin reunan väri, esim. `"#2e7d32"` (valinnainen) |
| `max_posts_per_run`, `max_age_days` | ks. yllä |
| `sources[].id` | lyhyt pysyvä tunniste; `state.json`in avain. Älä vaihda, tai lähde seedataan uudelleen |
| `sources[].type` | `rss` |
| `sources[].name` | näytetään otsikon yläpuolella (valinnainen) |
| `sources[].url` | syötteen osoite |
| `sources[].categories` | postattavat kategoriat; tyhjä tai puuttuva = kaikki |
| `sources[].excerpt_length` | otteen enimmäispituus, oletus 300 |

Postausten kuva on `assets/avatar.png` (Vihreät Kirkkonummi -logo valkoisena Vihreiden
tummanvihreällä `#006845`), ja `avatar_url` osoittaa sen raw.githubusercontent.com-osoitteeseen.

Blogin tai aloitteiden lisääminen: `"categories": ["Tiedotteet", "Blogi", "Aloitteet"]`.

## Paikallinen testi

Webhookin osoite on salaisuus: pidä se repon ulkopuolella.

```sh
python -m uutisbotti --dry-run          # tulosta, mitä postattaisiin; ei postaa eikä muuta tilaa
python -m uutisbotti --seed             # merkitse kaikki nykyiset kohteet nähdyiksi postaamatta
DISCORD_WEBHOOK_URL="$(cat ~/.config/uutisbotti/webhook)" python -m uutisbotti   # oikea ajo
```

`--dry-run` ei tarvitse webhookia. Se näyttää myös ohitetut kohteet ja syyn (kategoria, ikä).
Kuivaharjoitus tuoreella `state.json`illa näyttää vain seedauksen; kokeile poistamalla
`state.json`ista yksi tunniste.

## GitHub Actions

- `feed.yml`: kerran tunnissa (ja käsin *Run workflow*). Secret: `DISCORD_WEBHOOK_URL`.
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
