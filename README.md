# presence-sim

Simulazione di presenza per luci smart: quando esci di casa, `presence-sim` accende e spegne le tue lampade nella fascia serale, in orari credibili, come se qualcuno fosse in casa.

## A chi serve

Va bene con 1 lampada, 3 lampade o 500 lampade, senza un ecosistema completo: basta che Home Assistant le controlli. Non servono abbonamenti, cloud o account di terze parti.

## Estensione Home Assistant (consigliata)

Dalla versione 0.4 è disponibile un'estensione di Home Assistant. Si installa da HACS e si configura tutta dall'interfaccia: non serve il terminale e non serve Python.

### Installazione

Presence Sim non è ancora nel catalogo pubblico. Si aggiunge con il suo indirizzo GitHub, in un minuto.

**Home Assistant 2026.11 o successivo** (HACS è integrato e si chiama Marketplace):

1. Vai in Impostazioni → Marketplace. Al primo accesso accetta l'avviso.
2. In alto a destra scegli "Add from link".
3. Incolla `https://github.com/Giuricx/presence-sim` e premi Add. Al primo uso collega GitHub con il codice che appare.
4. Cerca "Presence Sim", installa e riavvia Home Assistant.

**Home Assistant dalla 2025.1 alla 2026.10** (con HACS installato, vedi https://hacs.xyz):

1. Apri HACS → Integrazioni.
2. Apri il menu in alto a destra → Repository personalizzati.
3. Incolla `https://github.com/Giuricx/presence-sim`, scegli il tipo "Integration" e aggiungi.
4. Cerca "Presence Sim", installa e riavvia Home Assistant.

Poi, in tutti e due i casi: Impostazioni → Dispositivi e servizi → Aggiungi integrazione → Presence Sim.

Scorciatoia: [Aggiungi Presence Sim a Home Assistant](https://my.home-assistant.io/redirect/hacs_repository/?owner=Giuricx&repository=presence-sim&category=integration).

### Configurazione guidata

La procedura ti chiede, un passo alla volta:

1. **Lampade**: scegli le lampade da usare, una o quante vuoi. Le stanze sono le aree di Home Assistant (Impostazioni → Aree e zone); una lampada senza area diventa una stanza da sola.
2. **Orari**: l'ora di dormire e se iniziare al tramonto o a un'ora fissa.
3. **Avvio automatico quando esci**: scegli le persone o i telefoni da controllare. Se non scegli nessuno, avvii e fermi la simulazione dal pulsante.

Le impostazioni si cambiano in qualsiasi momento dal pulsante **Configura** dell'integrazione (Impostazioni → Dispositivi e servizi → Presence Sim).

### Uso

- **Pulsante**: trovi il pulsante "Simulazione presenza" tra le entità di Presence Sim. Aggiungilo a una scheda del pannello. È acceso mentre la simulazione è in corso: accendilo per avviare, spegnilo per fermare e spegnere le luci accese dalla simulazione.
- **Automazione**: se hai scelto persone o telefoni, la simulazione parte da sola quando sono tutti fuori casa (fuori dalla zona "casa") e si ferma quando qualcuno rientra. Se Home Assistant si riavvia mentre sei fuori, riparte da sola.

### Cosa fa

- Finestra serale: dal tramonto (calcolato con la posizione impostata in Home Assistant) all'ora di dormire.
- Le stanze si accendono in ordine casuale, una dopo l'altra, con attese di 1–8 minuti per la prima e 5–20 minuti tra le stanze. Ogni stanza resta accesa 30–90 minuti, mai oltre l'ora di dormire.
- Una stanza con molte lampade si accende e si spegne con una sola chiamata a Home Assistant: funziona anche con centinaia di lampade. Se le stanze sono troppe per il tempo fino a dormire, quelle in eccesso restano spente.
- Le luci già accese prima di partire non vengono toccate. Fermando la simulazione si spengono solo le luci accese da lei.
- Fuori da questa versione: la routine di movimento tra le stanze (v0.2) e l'apprendimento dalle tue abitudini (v0.3).

Limite noto: se Home Assistant si riavvia mentre la simulazione è in corso, le luci che aveva acceso restano accese. La simulazione riparte da sola solo se l'avvio automatico è attivo e sei fuori casa.

## Uso da terminale (v0.1)

Il programma da terminale resta disponibile come alternativa. Non serve HACS.

### Come funziona

- Si comanda da terminale: `presence-sim start`, `stop`, `status`, `plan`.
- Una finestra serale: dal tramonto (calcolato da latitudine e longitudine) fino all'ora di dormire.
- Le lampade sono raggruppate in "stanze": ogni stanza si accende e si spegne insieme.
- Le stanze si accendono in ordine casuale, una dopo l'altra, con attese e durate casuali ma realistiche.
- Le luci già accese prima di partire non vengono toccate.
- `stop` (o Ctrl+C) spegne solo le luci accese dalla simulazione.
- Nessuna dipendenza esterna: solo la libreria standard di Python 3.11 o successivo.

### Requisiti

- Python 3.11 o successivo.
- Home Assistant, che già controlla le tue lampade (Hue, Tuya, Shelly, Zigbee, Matter e tante altre marche).
- Un token di Home Assistant: nel tuo profilo (in basso a sinistra) → Sicurezza → Token di accesso a lungo termine → Crea token. Copialo subito, perché Home Assistant lo mostra una volta sola.

### Installazione

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e .
export HA_TOKEN="il-tuo-token"   # Windows PowerShell: $env:HA_TOKEN = "il-tuo-token"
```

### Configurazione

Copia `config.example.toml` in `config.toml` e modificalo. Esempio minimo con 3 lampade, una per stanza:

```toml
[home_assistant]
url = "http://homeassistant.local:8123"

[home]
latitude = 45.4642
longitude = 9.1900
timezone = "Europe/Rome"
bedtime = "23:30"

[[rooms]]
name = "soggiorno"
[[rooms.lamps]]
entity_id = "light.salotto"

[[rooms]]
name = "cucina"
[[rooms.lamps]]
entity_id = "light.cucina"

[[rooms]]
name = "camera"
[[rooms.lamps]]
entity_id = "light.camera"
```

Se hai una sola stanza con 3 lampade, metti le 3 lampade nella stessa `[[rooms]]`: si accenderanno e spegneranno insieme.

Opzioni:
- `evening_start = "sunset"` (default) oppure un orario `"HH:MM"`.
- `min_on_minutes` / `max_on_minutes` per ogni stanza (default 30 e 90).
- `name` e `brightness` (da 1 a 255) per ogni lampada.
- `seed = 42` in cima al file per avere sempre gli stessi orari (utile per le prove).

### Comandi

```bash
presence-sim plan      # anteprima della serata, non tocca le luci
presence-sim start     # avvia la simulazione (lascialo in esecuzione)
presence-sim status    # cosa sta facendo adesso e cosa farà dopo
presence-sim stop      # ferma e riporta le luci allo stato iniziale
```

`-c altro.toml` per usare un altro file di configurazione. I file di stato stanno in `~/.presence-sim` (si cambia con `--state-dir` o con la variabile `PRESENCE_SIM_STATE_DIR`).

## Test

Test del programma da terminale:

```bash
pip install -e ".[dev]"
pytest
```

Test dell'estensione Home Assistant (scarica Home Assistant, circa 2 minuti):

```bash
pip install -e ".[dev,ha-test]"
pytest tests_ha
```

## Roadmap

- **v0.1** (disponibile): comandi start/stop/status/plan, finestra serale dal tramonto, stanze con orari casuali, ripristino sicuro.
- **v0.2** (in programma): routine di movimento tra le stanze (soggiorno → cucina → bagno → camera) e passaggi dal corridoio.
- **v0.3** (in programma): impara dagli ultimi 7–14 giorni e replica le tue serate tipiche.
- **v0.4** (questa versione): estensione HACS con configurazione dall'interfaccia, pulsante "Simulazione presenza" e avvio automatico quando esci.

## Licenza

MIT
