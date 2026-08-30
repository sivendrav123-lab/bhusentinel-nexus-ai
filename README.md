# BHUSENTINEL NEXUS AI — SIH26001 Complete Prototype

This version covers the major SIH26001 workflow in one deployable Flask/PWA prototype:

1. Live weather and rainfall via Open-Meteo
2. Live modeled soil-moisture field from the weather provider
3. Random Forest ML risk engine
4. GIS risk heatmap with OpenStreetMap + satellite imagery basemap
5. Terrain/elevation fields and a clearly labeled prototype slope prior
6. Historical/reference landslide inventory interface
7. Geo-tagged citizen/field photo/video reporting
8. Human verification workflow
9. Emergency priority queue
10. Alert pipeline with optional Twilio SMS
11. Multilingual field-report selection
12. PWA/offline shell for low-connectivity environments
13. Cloud-ready Render deployment

IMPORTANT DATA INTEGRITY NOTE
The current ML training data is synthetic prototype data and the terrain/NDVI fields are proxies.
Do NOT claim operational accuracy or official real-time satellite/DEM analytics.
For a production-quality SIH demonstration, replace these with validated official data:
- Historical landslide inventory: ISRO/NRSC Landslide Atlas and GSI inventory
- Terrain: SRTM/CartoDEM/other approved DEM and calculate slope/aspect/curvature
- Satellite: Sentinel-1/Sentinel-2 or ISRO/Bhuvan feed
- Rainfall: IMD API where access is available
- Soil moisture: actual ESP32/LoRa telemetry or validated remote-sensing data

The UI deliberately says "prototype" and "human verification required" so the demo remains defensible.

## Windows deployment

Replace your existing app.py and requirements.txt with these files, copy the templates/static folders, then:

py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python app.py

Open http://127.0.0.1:5000

## Push to GitHub

git add .
git commit -m "Upgrade BhuSentinel SIH26001 complete prototype"
git push origin main

Render will redeploy if the existing service is connected to the repository.

## Optional real SMS

Set these Render environment variables:
TWILIO_ACCOUNT_SID
TWILIO_AUTH_TOKEN
TWILIO_FROM
ALERT_TO

Without them, the system records an auditable APP/SIMULATION alert instead of pretending an SMS was sent.

## Demo sequence for SIH

1. Home → show NER live watchlist
2. Live Map → show weather-linked risk points + satellite basemap
3. AI Lab → select Gangtok/Tawang and run Current/+25/+50/+100% rainfall
4. Field Report → capture GPS and upload a crack/slope photo
5. Response → run the alert pipeline
6. Intelligence → show prioritized locations
7. Explain honestly: live weather is real; ML is a prototype trained on synthetic scenarios; official datasets are the next validation layer.


## Render build fix
This package pins Python 3.11.9 and NumPy/SciPy/scikit-learn versions with published
binary wheels. The build command uses `--only-binary=:all:` so Render does not attempt
to compile SciPy/scikit-learn from source. If the existing Render service has a
dashboard Build Command override, set it to:
`pip install --upgrade pip && pip install --only-binary=:all: -r requirements.txt`
and Runtime to Python 3.11.


## Final Render dependency fix
NumPy and SciPy are intentionally not pinned separately. scikit-learn selects
compatible dependency versions for the Render Python runtime. The deployment
uses Python 3.12.10 and binary wheels only, avoiding source compilation.
