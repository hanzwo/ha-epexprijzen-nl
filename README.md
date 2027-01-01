# epexprijzen.nl – Home Assistant custom component

A Home Assistant custom integration that fetches Dutch dynamic energy prices from [epexprijzen.nl](https://epexprijzen.nl). It uses the beta API v2 and provides hourly or quarterly price data as sensors.

## Features

- Current energy price sensor (with full `today` / `tomorrow` price lists as attributes)
- Current feed-in price sensor, when available
- Lowest, highest and average price sensors for today and tomorrow
- Supports 36 Dutch energy providers and contract variants
- Hourly or quarterly (15-minute) price intervals
- Configurable via the Home Assistant UI (no YAML required)
- Compatible with [apexcharts-card](https://github.com/RomRider/apexcharts-card) for price charts

## Installation

### HACS (recommended)

1. Open HACS in Home Assistant.
2. Go to **Integrations** → click the three dots menu → **Custom repositories**.
3. Add this repository URL and select category **Integration**.
4. Search for **epexprijzen.nl** and install it.
5. Restart Home Assistant.

### Manual

1. Copy the `custom_components/epexprijzen` folder into your Home Assistant `config/custom_components/` directory.
2. Restart Home Assistant.

## Configuration

1. Go to **Settings → Integrations → Add integration**.
2. Search for **epexprijzen.nl**.
3. Select your energy provider and price interval (hourly or quarterly).
4. Click **Submit**.

You can add multiple entries if you want to compare prices across providers.

## Sensors

Each configured entry creates the following sensors:

| Sensor | Description | Extra attributes |
|--------|-------------|-----------------|
| **Huidige prijs** | Price for the current period | `today`, `tomorrow`, `energy_tax`, `provider_charge`, `current_period` |
| **Huidige terugleverprijs** | Feed-in price for the current period, when known | – |
| **Laagste prijs vandaag** | Lowest price today | `timestamp`, `local_time` |
| **Hoogste prijs vandaag** | Highest price today | `timestamp`, `local_time` |
| **Gemiddelde prijs vandaag** | Average price today | – |
| **Laagste prijs morgen** | Lowest price tomorrow (available ~13:00) | `timestamp`, `local_time` |
| **Hoogste prijs morgen** | Highest price tomorrow | `timestamp`, `local_time` |
| **Gemiddelde prijs morgen** | Average price tomorrow | – |

All prices are in **€/kWh**. Consumption prices include applicable taxes and provider surcharges. Feed-in prices include VAT and deduct costs, without netting; zero and negative prices are possible.

The price lists contain `start`, `end`, `price` and, when known, `feed_in`. Times are ISO 8601 UTC strings; `start` is inclusive and `end` exclusive. `tomorrow` is `null` until prices are available. The integration uses cached prices during temporary API failures and stops showing a price when its time slot ends.

## Dashboard example

After installing [apexcharts-card](https://github.com/RomRider/apexcharts-card), use the following card configuration to display today's and tomorrow's prices:

```yaml
type: custom:apexcharts-card
graph_span: 48h
span:
  start: day
now:
  show: true
  label: Nu
header:
  show: true
  title: Elektriciteitsprijzen (€/kWh)
yaxis:
  - decimals: 2
    min: ~0
    max: "|+0.05|"
series:
  - entity: sensor.engie_hourly_huidige_prijs
    stroke_width: 2
    name: Vandaag
    float_precision: 4
    type: line
    curve: stepline
    data_generator: |
      return (entity.attributes.today || []).map((item) => [new Date(item.start).getTime(), item.price]);
  - entity: sensor.engie_hourly_huidige_prijs
    stroke_width: 2
    name: Morgen
    float_precision: 4
    type: line
    curve: stepline
    opacity: 0.5
    color: grey
    data_generator: |
      return (entity.attributes.tomorrow || []).map((item) => [new Date(item.start).getTime(), item.price]);
```

## Supported providers

| Provider | API slug |
|----------|----------|
| ANWB Energie | `anwb-energie` |
| Budget Energie | `budget-energie` |
| Coolblue Energie | `coolblue-energie` |
| DELTA Energie | `delta-energie` |
| easyEnergy | `easyenergy` |
| Eneco | `eneco` |
| Energie VanOns | `energie-vanons` |
| Energiedirect | `energiedirect` |
| Energiek | `energiek` |
| EnergyZero | `energyzero` |
| Engie | `engie` |
| Essent | `essent` |
| Frank Energie | `frank-energie` |
| Frank Energie (Slim terugleveren) | `frank-energie-slim` |
| Greenchoice | `greenchoice` |
| Groenpand | `groenpand` |
| Hegg | `hegg` |
| Holland Energie | `holland-energie` |
| Innova | `innova` |
| LiveEnergy | `liveenergy` |
| Mega | `mega` |
| NextEnergy | `nextenergy` |
| Noord Energie | `noord-energie` |
| Oxxio | `oxxio` |
| PowerPeers | `powerpeers` |
| Pure Energie | `pure-energie` |
| Quatt Energy | `quatt-energy` |
| SamenOm | `samenom` |
| SamSam | `samsam` |
| Sunergy | `sunergy` |
| Tibber | `tibber` |
| TinQE (DynamischSlim) | `tinqe` |
| VandeBron | `vandebron` |
| Vattenfall | `vattenfall` |
| Ventum | `ventum` |
| Zonneplan | `zonneplan` |

## Data source

Prices are fetched from the [epexprijzen.nl API v2](https://epexprijzen.nl/api-documentatie), which is in beta and may change. Tomorrow's prices are typically available around **13:00**. The integration polls every **30 minutes**; new prices can therefore take up to 30 minutes to appear. Cached sensor values update at each hour or quarter-hour boundary. API requests are shared between the sensors of each entry and rate-limited across entries.

API v2 no longer lists Atoom Alliantie. An existing entry for an unsupported provider cannot load until a supported provider is selected in its options; it is not changed automatically.

## Debug logging

In Home Assistant, open **Settings → Devices & services → epexprijzen.nl** and select **Enable debug logging** from the integration menu. Disable it again to download the log. Alternatively, add the following to `configuration.yaml` and restart Home Assistant (if `logger` is already configured, add only the entry under its existing `logs`):

```yaml
logger:
  default: warning
  logs:
    custom_components.epexprijzen: debug
```

Debug logs include API request status and timing, rate limiting, price counts, cache use, and current time slots and prices. Review logs before sharing them.

## Tests

With Python 3.13, install `requirements_test.txt` in a virtual environment and run `python -m pytest`.

## License

MIT
