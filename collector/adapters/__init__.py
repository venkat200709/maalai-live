from collector.adapters import aemo, caiso, eco2mix, elexon, npp, ons, taipower
from collector.adapters.base import Adapter

ADAPTERS: dict[str, Adapter] = {
    "aemo": aemo.AEMO,
    "caiso": caiso.CAISO,
    "eco2mix": eco2mix.ECO2MIX,
    "elexon": elexon.ELEXON,
    "npp": npp.NPP,
    "ons": ons.ONS,
    "taipower": taipower.TAIPOWER,
}
