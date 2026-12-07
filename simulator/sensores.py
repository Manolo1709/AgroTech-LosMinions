"""Lee el protocolo Arduino `temperatura,humedad_ambiental,luz` y lo envía a AgroTech."""

from __future__ import annotations

import os
import time

import httpx
from dotenv import load_dotenv

PARCEL_NAME = "datos-reales"
load_dotenv()


def parse_line(line: str) -> tuple[float, float, float] | None:
    parts = line.strip().split(",")
    if len(parts) != 3:
        return None
    try:
        temperature, humidity, light = (float(part) for part in parts)
    except ValueError:
        return None
    if not (-40 <= temperature <= 70 and 0 <= humidity <= 100 and 0 <= light <= 200000):
        return None
    return temperature, humidity, light


def main() -> None:
    import serial

    api_url = os.getenv("ARDUINO_API_URL", "http://localhost:8000/api").rstrip("/")
    api_key = os.getenv("TILTH_API_KEY", "")
    port = os.getenv("ARDUINO_SERIAL_PORT", "COM3")
    baud = int(os.getenv("ARDUINO_BAUD_RATE", "9600"))
    if not api_key:
        raise SystemExit("Configura TILTH_API_KEY en el entorno antes de iniciar el lector.")

    headers = {"X-API-Key": api_key, "Accept": "application/json"}
    with httpx.Client(timeout=15) as client:
        dashboard = client.get(f"https://tilth.es/api/dashboard", headers=headers)
        dashboard.raise_for_status()
        print(f"Dashboard API {api_url} conectado; {len(dashboard.json().get('parcels', []))} parcelas encontradas.")
        for parcel in dashboard.json().get("parcels", []):
            print(f"  - {parcel.get('name', '').strip()} (id={parcel.get('id')})")
        parcel = next((p for p in dashboard.json().get("parcels", [])
                       if p.get("name", "").strip().casefold() == PARCEL_NAME), None)
        if parcel is None:
            raise SystemExit(f"No aparece la parcela {PARCEL_NAME!r} en el dashboard API.")
        parcel_id = int(parcel["id"])
        with serial.Serial(port, baud, timeout=2) as arduino:
            time.sleep(2)
            print(f"Arduino conectado en {port}; parcela API {PARCEL_NAME} (id={parcel_id}). Ctrl+C para parar.")
            while True:
                line = arduino.readline().decode("utf-8", errors="replace").strip()
                values = parse_line(line)
                if values is None:
                    continue
                temperature, humidity, light = values
                try:
                    response = client.post(
                        f"https://tilth.es/api/m2m/arduino/readings", headers=headers,
                        json={"parcel_id": parcel_id, "temperature_c": temperature,
                            "humidity_percent": humidity, "light_raw": light},
                    )
                except httpx.RequestError as error:
                    raise RuntimeError(f"No se pudo enviar la lectura a la API: {error}") from error
                try:
                    response.raise_for_status()
                except httpx.HTTPStatusError as error:
                    detail = response.text[:500].strip()
                    raise RuntimeError(
                        f"La API rechazó la lectura (HTTP {response.status_code}): "
                        f"{detail or error}. Comprueba que ejecutas el código actualizado."
                    ) from error
                print(f"Lecturas guardadas: {response.json()['readings']}")


if __name__ == "__main__":
    main()
