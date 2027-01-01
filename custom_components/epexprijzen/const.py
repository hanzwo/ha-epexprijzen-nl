"""Constants for the epexprijzen.nl integration."""

DOMAIN = "epexprijzen"

CONF_PROVIDER = "provider"
CONF_INTERVAL = "price_interval"

INTERVAL_HOURLY = "hourly"
INTERVAL_QUARTERLY = "quarterly"

DEFAULT_SCAN_INTERVAL = 1800  # 30 minutes

API_URL = "https://api.epexprijzen.nl/v2/prices/{provider}/{interval}"
USER_AGENT = "ha-epexprijzen-nl/2.0.0"
API_CLIENT = "_api_client"

PROVIDERS: dict[str, str] = {
    "anwb-energie": "ANWB Energie",
    "budget-energie": "Budget Energie",
    "coolblue-energie": "Coolblue Energie",
    "delta-energie": "DELTA Energie",
    "easyenergy": "easyEnergy",
    "eneco": "Eneco",
    "energie-vanons": "Energie VanOns",
    "energiedirect": "Energiedirect",
    "energiek": "Energiek",
    "energyzero": "EnergyZero",
    "engie": "Engie",
    "essent": "Essent",
    "frank-energie": "Frank Energie",
    "frank-energie-slim": "Frank Energie (Slim terugleveren)",
    "greenchoice": "Greenchoice",
    "groenpand": "Groenpand",
    "hegg": "Hegg",
    "holland-energie": "Holland Energie",
    "innova": "Innova",
    "liveenergy": "LiveEnergy",
    "mega": "Mega",
    "nextenergy": "NextEnergy",
    "noord-energie": "Noord Energie",
    "oxxio": "Oxxio",
    "powerpeers": "PowerPeers",
    "pure-energie": "Pure Energie",
    "quatt-energy": "Quatt Energy",
    "samenom": "SamenOm",
    "samsam": "SamSam",
    "sunergy": "Sunergy",
    "tibber": "Tibber",
    "tinqe": "TinQE (DynamischSlim)",
    "vandebron": "VandeBron",
    "vattenfall": "Vattenfall",
    "ventum": "Ventum",
    "zonneplan": "Zonneplan",
}
